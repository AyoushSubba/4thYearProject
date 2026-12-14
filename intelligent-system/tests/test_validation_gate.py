import pytest
from pydantic import ValidationError

from src.rag.contracts import Citation, RejectionExplanation
from src.rules.deadline_calculator import calculate_deadline
from src.rules.validation_gate import apply_validation_gate
from tests.conftest import REF_DATE


def _rule():
    return {
        "rule_id": "RULE-CLAIM-DOC-7D", "authority": "SHA / Insurer", "allowed_recourse": "Submit documents within 7 days.",
        "protection_note": "No cash for covered packages.", "source_title": "SOP", "clause_ref": "Post-Discharge",
    }


def _dl(days=3):
    return calculate_deadline(days, 7, "calendar", reference_date=REF_DATE)


def test_ungrounded_citation_is_stripped(mk, chunks):
    resp = mk(citations=[Citation(chunk_id="c1", source_title="S"), Citation(chunk_id="FAKE", source_title="S")])
    out, rep = apply_validation_gate(resp, chunks, [_rule()], [_dl()])
    assert [c.chunk_id for c in out.citations] == ["c1"]
    assert rep["removed_invalid_citations"] == 1 and rep["passed"] is False


def test_no_citations_and_no_rules_hard_blocks(mk, chunks):
    resp = mk(citations=[Citation(chunk_id="FAKE", source_title="S")])
    out, rep = apply_validation_gate(resp, chunks, [], [])
    assert out.status == "insufficient_context" and rep["blocked_ungrounded"]
    assert "14555" in out.suggested_next_step


def test_model_deadline_text_is_replaced_by_python_math(mk, chunks):
    resp = mk(deadline_guidance="You have 90 days to act.")
    out, rep = apply_validation_gate(resp, chunks, [_rule()], [_dl(3)])
    assert "90 days" not in out.deadline_guidance
    assert "4 day(s) remaining" in out.deadline_guidance and "RULE-CLAIM-DOC-7D" in out.deadline_guidance
    assert rep["overrode_deadlines"]


def test_expired_window_is_reported_as_expired(mk, chunks):
    out, _ = apply_validation_gate(mk(), chunks, [_rule()], [_dl(10)])
    assert "Deadline passed 3 day(s) ago" in out.deadline_guidance


def test_insufficient_with_rules_and_citation_is_upgraded_with_rule_recourse(mk, chunks):
    resp = mk(status="insufficient_context")
    out, _ = apply_validation_gate(resp, chunks, [_rule()], [_dl()])
    assert out.status == "answered" and "Submit documents within 7 days." in out.suggested_next_step


@pytest.mark.xfail(strict=True, reason="BUG: default 'Not specified...' string is truthy, so the rule's protection note is never applied")
def test_rule_protection_note_applied_when_model_gave_none(mk, chunks):
    out, _ = apply_validation_gate(mk(), chunks, [_rule()], [_dl()])
    assert out.beneficiary_protection_note == "No cash for covered packages."


@pytest.mark.xfail(strict=True, reason="GAP: model-invented recourse survives when status is 'answered' and a citation is valid")
def test_invented_recourse_is_replaced_by_rule_recourse(mk, chunks):
    resp = mk(suggested_next_step="File a writ petition at the High Court within 90 days.")
    out, _ = apply_validation_gate(resp, chunks, [_rule()], [_dl()])
    assert "writ petition" not in out.suggested_next_step


@pytest.mark.xfail(strict=True, reason="GAP: with no matching rule, a model-written deadline passes through unverified")
def test_unverified_deadline_is_blocked_when_no_rule_matches(mk, chunks):
    resp = mk(deadline_guidance="You must appeal within 90 days.")
    out, _ = apply_validation_gate(resp, chunks, [], [])
    assert "90 days" not in out.deadline_guidance


@pytest.mark.xfail(strict=True, raises=ValidationError, reason="BUG: contracts.phase Literal only allows phase_1, but gate/phase 3 set other values")
def test_gated_response_round_trips_through_contract(mk, chunks):
    out, _ = apply_validation_gate(mk(), chunks, [_rule()], [_dl()])
    RejectionExplanation.model_validate(out.model_dump())
