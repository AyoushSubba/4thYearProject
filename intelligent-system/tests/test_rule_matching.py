from src.rules.deadline_calculator import filter_matching_rules


def rule(rule_id, category, role):
    return {"rule_id": rule_id, "category": category, "applies_to_role": role}


def test_beneficiary_does_not_receive_provider_claim_appeal():
    rows = [rule("PROVIDER-APPEAL", "claim_rejection_appeal", "provider"), rule("BOTH", "grievance_appeal", "both")]
    got = filter_matching_rules(rows, "appeal a rejected claim", user_role="beneficiary")
    assert got == []


def test_provider_gets_provider_claim_appeal():
    rows = [rule("PROVIDER-APPEAL", "claim_rejection_appeal", "provider")]
    got = filter_matching_rules(rows, "appeal a claim rejected by insurer", user_role="provider")
    assert [r["rule_id"] for r in got] == ["PROVIDER-APPEAL"]


def test_both_role_rule_matches_both_sides():
    rows = [rule("BOTH", "grievance_appeal", "both")]
    for role in ("beneficiary", "provider"):
        assert filter_matching_rules(rows, "appeal after DGNO decision", user_role=role)


def test_rejection_code_does_not_grant_appeal_right():
    rows = [rule("PROVIDER-APPEAL", "claim_rejection_appeal", "provider")]
    assert filter_matching_rules(rows, "claim rejected REJ DOC 01", user_role="beneficiary", rejection_code="REJ DOC 01") == []
