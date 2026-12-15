from __future__ import annotations

import re
from typing import Any

from src.rag.contracts import RejectionExplanation
from src.rules.deadline_calculator import DeadlineResult

UNVERIFIED_DAYS_RE = re.compile(r"\b\d+\s*(?:calendar\s+|working\s+)?days?\b", re.IGNORECASE)


def apply_validation_gate(
    response: RejectionExplanation,
    retrieved_chunks: list[dict[str, Any]],
    matched_rules: list[dict[str, Any]],
    deadlines: list[DeadlineResult],
) -> tuple[RejectionExplanation, dict[str, Any]]:
    valid_ids = {c["chunk_id"] for c in retrieved_chunks if "chunk_id" in c}
    original_count = len(response.citations)
    valid_citations = [c for c in response.citations if c.chunk_id in valid_ids]
    removed_count = original_count - len(valid_citations)

    overrode_deadlines = False
    blocked_ungrounded = False
    updates: dict[str, Any] = {
        "phase": "phase_2_deterministic_gate",
        "citations": valid_citations,
    }

    # Case 1: No valid PDF citations AND no deterministic rules -> hard block
    if not valid_citations and not matched_rules:
        blocked_ungrounded = True
        updates["status"] = "insufficient_context"
        updates["deadline_guidance"] = (
            "No verified AB-PMJAY rule or policy chunk supports a deadline for this query."
        )
        updates["suggested_next_step"] = (
            "Contact the AB-PMJAY helpline (14555 / 1800-111-565) or your hospital PMAM "
            "with your exact rejection code and discharge summary."
        )
    else:
        # Case 2: Deterministic rules matched -> enforce deadlines (or limit if date missing), recourse & protection
        if matched_rules:
            overrode_deadlines = True
            if deadlines:
                updates["deadline_guidance"] = "\n".join(
                    f"- **{r['authority']}** (`{r['rule_id']}`): {dl.summary} "
                    f"[Source: {r['source_title']}, {r['clause_ref']}]"
                    for r, dl in zip(matched_rules, deadlines)
                )
            else:
                updates["deadline_guidance"] = "\n".join(
                    f"- **{r['authority']}** (`{r['rule_id']}`): Limit is {r['max_deadline_days']} "
                    f"{r['day_type']} days (provide rejection/discharge date to calculate remaining days). "
                    f"[Source: {r['source_title']}, {r['clause_ref']}]"
                    for r in matched_rules
                )

            updates["suggested_next_step"] = "\n".join(
                f"- {r['allowed_recourse']} ({r['authority']})" for r in matched_rules
            )

            if response.status == "insufficient_context" and valid_citations:
                updates["status"] = "answered"

            note = (response.beneficiary_protection_note or "").strip()
            if not note or "not specified" in note.lower():
                updates["beneficiary_protection_note"] = matched_rules[0]["protection_note"]

        # Case 3: Citations exist but no deterministic rule matched -> block unverified day limits
        elif not matched_rules and UNVERIFIED_DAYS_RE.search(response.deadline_guidance or ""):
            updates["deadline_guidance"] = (
                "No deterministic deadline rule matched this query; verify exact timelines in the cited "
                "policy document or contact AB-PMJAY helpline 14555."
            )

    validated = response.model_copy(update=updates)
    gate_report = {
        "passed": not blocked_ungrounded and removed_count == 0,
        "removed_invalid_citations": removed_count,
        "deterministic_rules_applied": [r["rule_id"] for r in matched_rules],
        "overrode_deadlines": overrode_deadlines,
        "blocked_ungrounded": blocked_ungrounded,
    }
    return validated, gate_report
