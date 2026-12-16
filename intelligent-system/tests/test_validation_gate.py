from datetime import datetime, timezone
from src.rag.contracts import Citation, RejectionExplanation
from src.rules.deadline_calculator import RuleDeadlineResult
from src.rules.validation_gate import apply_validation_gate


def _rule(status="verified_in_corpus"):
    return {
        "rule_id": "RULE-GRV-BEN-PROV-48H",
        "authority": "District Grievance Nodal Officer (DGNO)",
        "allowed_recourse": "Register the grievance with the DGNO.",
        "protection_note": "Covered package services must follow cashless rules.",
        "source_title": "NHA Grievance Guidelines",
        "source_page": 10,
        "anchor_event": "grievance_registered",
        "deadline_value": 48,
        "deadline_unit": "hours",
        "verification_status": status,
    }


def _deadline():
    return RuleDeadlineResult(
        rule_id="RULE-GRV-BEN-PROV-48H",
        anchor_event="grievance_registered",
        event_at="2026-12-01T10:00:00+00:00",
        deadline_value=48,
        deadline_unit="hours",
        due_at="2026-12-03T10:00:00+00:00",
        remaining_seconds=86400,
        is_expired=False,
        summary="Time remaining: 24 hour(s); due 2026-12-03T10:00:00+00:00 (limit: 48 hours).",
    )


def _response(**kwargs):
    base = dict(status="answered", explanation="Policy-based explanation", suggested_next_step="Model suggestion", deadline_guidance="The model says 90 days.", citations=[])
    base.update(kwargs)
    return RejectionExplanation(**base)


def test_model_deadline_is_replaced_by_deterministic_calculation():
    out, report = apply_validation_gate(_response(), [], [_rule()], [_deadline()])
    assert "90 days" not in out.deadline_guidance
    assert "24 hour(s)" in out.deadline_guidance
    assert "RULE-GRV-BEN-PROV-48H" in report["deterministic_rules_applied"]


def test_unverified_rule_is_not_treated_as_authoritative():
    out, report = apply_validation_gate(_response(), [], [_rule("needs_review")], [])
    assert out.status == "insufficient_context"
    assert "needs_review" in out.deadline_guidance
    assert not report["passed"]


def test_invalid_citation_is_removed_and_reported():
    response = _response(citations=[Citation(chunk_id="bad", source_title="fake")])
    out, report = apply_validation_gate(response, [], [_rule()], [_deadline()])
    assert out.citations == []
    assert report["removed_invalid_citations"] == 1
    assert not report["passed"]


def test_no_rule_and_no_citation_abstains():
    out, report = apply_validation_gate(_response(), [], [], [])
    assert out.status == "insufficient_context"
    assert report["blocked_ungrounded"]
