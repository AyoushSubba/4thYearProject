import pytest

from src.rules.deadline_calculator import fetch_matching_rules


def _ids(q, code=None):
    return {r["rule_id"] for r in fetch_matching_rules("dsn", q, code)}


def test_code_match_is_case_insensitive_prefix(fake_rules_db):
    assert "RULE-CLAIM-DOC-7D" in _ids("what now", "rej doc 01")


def test_no_claim_context_no_document_rule(fake_rules_db):
    assert _ids("What documents are required to avail treatment?") == set()


def test_cash_demand_triggers_out_of_pocket(fake_rules_db):
    assert "RULE-OOP-CASH-15D" in _ids("hospital is asking for cash")


def test_appeal_keywords_trigger_appeal_rule(fake_rules_db):
    assert "RULE-GRV-APPEAL-30D" in _ids("how to reopen the grievance with SGNO")


def test_inactive_rule_is_never_returned(monkeypatch):
    from src.rules import deadline_calculator as dc
    from tests.conftest import _Conn
    conn = _Conn()
    conn._conn.execute("UPDATE deterministic_rules SET is_active = 0 WHERE rule_id = 'RULE-OOP-CASH-15D'")
    monkeypatch.setattr(dc.psycopg, "connect", lambda dsn: conn)
    assert "RULE-OOP-CASH-15D" not in _ids("hospital is asking for cash")


@pytest.mark.xfail(strict=True, reason="BUG: 'charge' substring matches inside 'discharge'")
def test_discharge_does_not_trigger_cash_rule(fake_rules_db):
    assert "RULE-OOP-CASH-15D" not in _ids("claim rejected, discharge summary missing")


@pytest.mark.xfail(strict=True, reason="BUG: 'appeal' keyword applies the DGNO/GRC appeal window to claim rejections")
def test_claim_appeal_question_does_not_get_grievance_appeal_window(fake_rules_db):
    assert "RULE-GRV-APPEAL-30D" not in _ids("Can I appeal a rejected cosmetic dental implant claim?")
