from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import psycopg
import re

RULES_SQL_FILE = Path("src/database/phase2_rules.sql")


@dataclass(frozen=True)
class DeadlineResult:
    days_elapsed: int
    max_deadline_days: int
    day_type: str
    days_remaining: int
    is_expired: bool
    due_date: str
    summary: str


def _add_working_days(start: date, working_days: int, holidays: set[date] | None = None) -> date:
    holidays = holidays or set()
    current = start
    added = 0
    while added < working_days:
        current += timedelta(days=1)
        # India public/hospital admin standard: skip Sundays (weekday() == 6) and gazetted holidays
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
        summary = f"Final day today ({due.isoformat()}) within the {max_deadline_days}-{day_type}-day limit."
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
    sql = RULES_SQL_FILE.read_text(encoding="utf-8")
    with psycopg.connect(dsn) as conn:
        conn.execute(sql)
        conn.commit()


CASH_DEMAND_RE = re.compile(
    r"\b(cash|pay|money|charge|charges|out-of-pocket|extort)\b",
    re.IGNORECASE,
)


def fetch_matching_rules(
    dsn: str,
    query_text: str,
    rejection_code: str | None = None,
) -> list[dict[str, Any]]:
    q_lower = query_text.lower()
    code_upper = (rejection_code or "").strip().upper()

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT rule_id, category, rejection_code, authority,
                       max_deadline_days, day_type, allowed_recourse,
                       protection_note, source_title, clause_ref, effective_date
                FROM deterministic_rules
                WHERE is_active = TRUE
                """
            )
            cols = [d[0] for d in cur.description]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]

    has_claim_context = bool(code_upper) or any(
        k in q_lower for k in ("reject", "claim", "discharge", "denied", "pre-auth", "preauth", "pending")
    )
    has_grievance_appeal_context = any(
        k in q_lower for k in ("sgno", "grc", "dgno", "reopen", "grievance")
    )

    matched: list[dict[str, Any]] = []
    for row in rows:
        rule_code = (row.get("rejection_code") or "").upper()
        cat = row["category"]

        if code_upper and rule_code and rule_code in code_upper:
            matched.append(row)
        elif cat == "out_of_pocket_demand" and CASH_DEMAND_RE.search(q_lower):
            matched.append(row)
        elif cat == "missing_documents" and has_claim_context and any(k in q_lower for k in ("document", "discharge", "missing", "paper")):
            matched.append(row)
        elif cat == "grievance_appeal" and has_grievance_appeal_context and any(k in q_lower for k in ("appeal", "reopen", "sgno", "grc", "escalat")):
            matched.append(row)
        elif cat == "grievance_redressal" and any(k in q_lower for k in ("grievance", "complaint", "rejected", "dgno", "cgrms")):
            matched.append(row)

    return matched

    

