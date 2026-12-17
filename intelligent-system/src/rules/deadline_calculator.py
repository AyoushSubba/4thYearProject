from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
import re

import psycopg

RULES_SQL_FILE = Path("src/database/phase2_rules_v2.sql")


@dataclass(frozen=True)
class DeadlineResult:
    days_elapsed: int
    max_deadline_days: int
    day_type: str
    days_remaining: int
    is_expired: bool
    due_date: str
    summary: str


def _add_working_days(
    start: date, working_days: int, holidays: set[date] | None = None
) -> date:
    holidays = holidays or set()
    current = start
    added = 0
    while added < working_days:
        current += timedelta(days=1)
        if current.weekday() != 6 and current not in holidays:
            added += 1
    return current


def calculate_deadline(
    days_since_event: int,
    max_deadline_days: int,
    day_type: str = "calendar",
    reference_date: date | None = None,
    holidays: set[date] | None = None,
) -> DeadlineResult:
    today = reference_date or date.today()
    event_date = today - timedelta(days=max(0, days_since_event))

    if day_type == "working":
        due = _add_working_days(event_date, max_deadline_days, holidays=holidays)
        days_remaining = (due - today).days
    else:
        due = event_date + timedelta(days=max_deadline_days)
        days_remaining = max_deadline_days - days_since_event

    is_expired = days_remaining < 0
    if is_expired:
        summary = (
            f"Deadline passed {abs(days_remaining)} day(s) ago "
            f"(limit: {max_deadline_days} {day_type} days; due {due.isoformat()})."
        )
    elif days_remaining == 0:
        summary = (
            f"Final day today ({due.isoformat()}) within the "
            f"{max_deadline_days}-{day_type}-day limit."
        )
    else:
        summary = (
            f"{days_remaining} day(s) remaining "
            f"(limit: {max_deadline_days} {day_type} days; due {due.isoformat()})."
        )

    return DeadlineResult(
        days_elapsed=days_since_event,
        max_deadline_days=max_deadline_days,
        day_type=day_type,
        days_remaining=days_remaining,
        is_expired=is_expired,
        due_date=due.isoformat(),
        summary=summary,
    )


def init_rules_table(dsn: str) -> None:
    """Create/update the corpus-grounded v2 rule table."""
    sql = RULES_SQL_FILE.read_text(encoding="utf-8")
    with psycopg.connect(dsn) as conn:
        conn.execute(sql)
        conn.commit()


@dataclass(frozen=True)
class RuleDeadlineResult:
    rule_id: str
    anchor_event: str
    event_at: str
    deadline_value: int
    deadline_unit: str
    due_at: str
    remaining_seconds: int
    is_expired: bool
    summary: str


def calculate_rule_deadline(
    rule: dict[str, Any],
    event_at: datetime,
    now: datetime | None = None,
) -> RuleDeadlineResult:
    """Calculate a v2 deadline from its declared event anchor; never guess an anchor."""
    if event_at.tzinfo is None:
        event_at = event_at.replace(tzinfo=timezone.utc)
    current = now or datetime.now(event_at.tzinfo)
    if current.tzinfo is None:
        current = current.replace(tzinfo=event_at.tzinfo)

    value = int(rule["deadline_value"])
    unit = str(rule["deadline_unit"])
    if unit == "hours":
        delta = timedelta(hours=value)
    elif unit in {"calendar_days", "working_days"}:
        if unit == "working_days":
            raise ValueError("working_days arithmetic requires an explicit holiday calendar")
        delta = timedelta(days=value)
    else:
        raise ValueError(f"Unsupported deadline unit: {unit}")

    due = event_at + delta
    seconds = int((due - current).total_seconds())
    magnitude = abs(seconds)
    if unit == "hours":
        amount, human_unit = magnitude // 3600, "hour(s)"
    else:
        amount, human_unit = magnitude // 86400, "day(s)"

    if seconds < 0:
        summary = (
            f"Deadline passed {amount} {human_unit} ago; due {due.isoformat()} "
            f"(limit: {value} {unit})."
        )
    elif seconds == 0:
        summary = f"Deadline is due now ({due.isoformat()})."
    else:
        summary = (
            f"Time remaining: {amount} {human_unit}; due {due.isoformat()} "
            f"(limit: {value} {unit})."
        )

    return RuleDeadlineResult(
        rule["rule_id"], rule["anchor_event"], event_at.isoformat(), value,
        unit, due.isoformat(), seconds, seconds < 0, summary
    )


CATEGORY_TERMS = {
    "out_of_pocket_demand": (
        "cash", "money", "charge", "payment", "out-of-pocket",
        "extra amount", "pay", "fees"
    ),
    "grievance_redressal": (
        "grievance", "complaint", "cash demand", "demanding cash",
        "cash payment", "denied treatment", "card not returned", "cgrms"
    ),
    "grievance_appeal": (
        "grievance appeal", "appeal the grievance", "unsatisfied",
        "dgno decision", "dgrc decision", "sgrc decision",
        "appeal against the decision", "escalat"
    ),
    "claim_rejection_grievance": (
        "claim rejected", "claim rejection", "underpaid",
        "short paid", "full claim amount"
    ),
    "claim_rejection_appeal": (
        "claim rejected", "claim rejection", "appeal the claim",
        "rejected by insurer"
    ),
    "claim_payment": ("payment directed", "directed to pay", "claim payment"),
    "claim_processing": (
        "claim pending", "claim processing", "awaiting claim decision",
        "claim documents received"
    ),
    "claim_documents": (
        "claim documents", "upload documents", "missing documents",
        "discharge summary", "offlineclaim", "poor connectivity"
    ),
    "pre_authorisation": (
        "pre-authorisation", "preauthorisation", "pre-auth", "preauth"
    ),
}


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def _structured_beneficiary_rule_id(facts: dict[str, str], user_role: str) -> str | None:
    """Resolve the Table 1 beneficiary/provider grievance row from confirmed intake facts."""
    if user_role != "beneficiary":
        return None

    issue = (facts.get("issue") or "").strip().lower()
    hospital_status = (facts.get("hospital_status") or "").strip().lower()
    timing = (facts.get("incident_timing") or "").strip().lower()

    if hospital_status != "yes":
        return None
    if issue not in {"extra_money_demand", "treatment_denied"}:
        return None

    if timing == "before_discharge":
        return "RULE-GRV-BEN-PROV-48H"
    if timing in {"at_discharge", "after_discharge"}:
        return "RULE-GRV-BEN-PROV-15D"
    return None


def filter_matching_rules(
    rows: list[dict[str, Any]],
    query_text: str,
    user_role: str = "beneficiary",
    rejection_code: str | None = None,
    facts: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    if user_role not in {"beneficiary", "provider"}:
        raise ValueError("user_role must be 'beneficiary' or 'provider'")

    q = _normalise(query_text)
    code = (rejection_code or "").strip().lower()
    facts = facts or {}

    # Confirmed intake facts take precedence over broad keyword matches.
    structured_rule_id = _structured_beneficiary_rule_id(facts, user_role)
    if structured_rule_id:
        selected = [
            row for row in rows
            if row.get("rule_id") == structured_rule_id
            and row.get("applies_to_role") in {user_role, "both"}
            and row.get("verification_status") == "verified_in_corpus"
        ]
        if selected:
            # RULE-GRV-OOP-ANY-48H is intentionally not selected alongside
            # the more specific Table 1 rule because its timing conflicts
            # with the verified Table 1 distinction.
            return selected

    matched: list[dict[str, Any]] = []
    for row in rows:
        if row.get("applies_to_role") not in {user_role, "both"}:
            continue

        is_match = any(term in q for term in CATEGORY_TERMS.get(row.get("category"), ()))

        if row.get("category") == "claim_rejection_appeal":
            is_match = is_match or (
                "appeal" in q and "claim" in q
                and any(term in q for term in ("reject", "denied"))
            )
        if row.get("category") == "claim_rejection_grievance":
            is_match = is_match or (
                "claim" in q
                and any(term in q for term in ("reject", "underpaid", "short paid"))
            )
        if row.get("category") == "grievance_appeal":
            is_match = is_match or (
                "appeal" in q
                and any(term in q for term in ("dgno", "dgrc", "sgrc", "grievancedecision"))
            )
        if row.get("category") == "grievance_redressal":
            trigger = _normalise(row.get("trigger_condition", ""))
            if "before discharge" in trigger and "after discharge" in q:
                is_match = False
            if "at or after discharge" in trigger and "before discharge" in q:
                is_match = False

        if code and code in q and row.get("category") in {"claim_documents", "claim_processing"}:
            is_match = True

        if is_match:
            matched.append(row)

    return matched


def fetch_matching_rules(
    dsn: str,
    query_text: str,
    rejection_code: str | None = None,
    user_role: str = "beneficiary",
    facts: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Return v2 rules matching issue, confirmed intake facts and user role."""
    if user_role not in {"beneficiary", "provider"}:
        raise ValueError("user_role must be 'beneficiary' or 'provider'")

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT rule_id, category, applies_to_role, trigger_condition,
                       authority, deadline_value, deadline_unit, anchor_event,
                       allowed_recourse, escalates_to_rule_id, protection_note,
                       source_title, source_url, source_page, source_chunk_id,
                       source_check, verification_status, notes
                FROM deterministic_rules_v2
                WHERE is_active = TRUE
                ORDER BY rule_id
                """
            )
            cols = [description[0] for description in cur.description]
            rows = [dict(zip(cols, row)) for row in cur.fetchall()]

    return filter_matching_rules(
        rows,
        query_text=query_text,
        user_role=user_role,
        rejection_code=rejection_code,
        facts=facts,
    )
