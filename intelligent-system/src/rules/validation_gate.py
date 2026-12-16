from __future__ import annotations
import re
from typing import Any
from src.rag.contracts import RejectionExplanation
from src.rules.deadline_calculator import RuleDeadlineResult

UNVERIFIED_TIME_RE = re.compile(r"\b\d+\s*(?:calendar\s+|working\s+)?(?:days?|hours?)\b", re.I)

def apply_validation_gate(response: RejectionExplanation, retrieved_chunks: list[dict[str, Any]], matched_rules: list[dict[str, Any]], deadlines: list[RuleDeadlineResult]) -> tuple[RejectionExplanation, dict[str, Any]]:
    valid_ids = {c["chunk_id"] for c in retrieved_chunks if c.get("chunk_id")}
    valid_citations = [c for c in response.citations if c.chunk_id in valid_ids]
    removed = len(response.citations) - len(valid_citations)
    verified = [r for r in matched_rules if r.get("verification_status") == "verified_in_corpus"]
    review = [r for r in matched_rules if r.get("verification_status") != "verified_in_corpus"]
    deadline_by_id = {d.rule_id: d for d in deadlines}
    updates: dict[str, Any] = {"citations": valid_citations}
    blocked = False
    if not valid_citations and not verified:
        blocked = True
        updates.update(status="insufficient_context", deadline_guidance="No verified rule and supporting policy citation were available. No deadline is asserted.", suggested_next_step="Obtain the exact claim/pre-authorisation status and contact the AB-PMJAY helpline (14555) or the relevant District Grievance Nodal Officer.")
    if verified:
        lines = []
        for rule in verified:
            dl = deadline_by_id.get(rule["rule_id"])
            if dl:
                deadline_text = dl.summary
            elif rule.get("deadline_value") is not None:
                deadline_text = (f"The stated limit is {rule['deadline_value']} {rule['deadline_unit']}; "
                                 f"provide the date/time of '{rule['anchor_event']}' to calculate the remaining time.")
            else:
                deadline_text = "No deadline is specified in this rule."
            lines.append(f"- {rule['authority']} ({rule['rule_id']}): {deadline_text} Source: {rule['source_title']}, p.{rule['source_page']}.")
        updates["deadline_guidance"] = "\n".join(lines)
        updates["suggested_next_step"] = "\n".join(f"- {r['allowed_recourse']}" for r in verified)
        protection = next((r.get("protection_note") for r in verified if r.get("protection_note")), None)
        if protection:
            updates["beneficiary_protection_note"] = protection
        if response.status == "insufficient_context" and valid_citations:
            updates["status"] = "answered"
    elif UNVERIFIED_TIME_RE.search(response.deadline_guidance or ""):
        updates["deadline_guidance"] = "No verified deterministic rule supports the deadline stated by the model. Please verify the event date and policy source; no deadline is asserted."
    if review:
        review_note = "Some potentially relevant rules are marked needs_review in the source audit and are not treated as authoritative: " + ", ".join(r["rule_id"] for r in review) + "."
        updates["deadline_guidance"] = (updates.get("deadline_guidance", response.deadline_guidance) + "\n\n" + review_note).strip()
        if not verified:
            updates["status"] = "insufficient_context"
            updates["suggested_next_step"] = "The relevant rule is still under source review. Do not rely on an appeal deadline from this answer; confirm the current procedure with the State Health Agency or AB-PMJAY helpline (14555)."
    validated = response.model_copy(update=updates)
    report = {"passed": not blocked and removed == 0 and not review, "removed_invalid_citations": removed,
              "deterministic_rules_applied": [r["rule_id"] for r in verified],
              "rules_needing_review": [r["rule_id"] for r in review],
              "deadlines_calculated": list(deadline_by_id), "blocked_ungrounded": blocked}
    return validated, report
