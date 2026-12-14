import json

import pytest

from src.rag.contracts import ClaimQuery
from src.rules.deadline_calculator import calculate_deadline, fetch_matching_rules
from tests.conftest import GOLD_FILE, REF_DATE

CASES = json.loads(GOLD_FILE.read_text(encoding="utf-8"))["cases"]
IDS = [c["case_id"] for c in CASES]


def test_case_ids_unique():
    assert len(set(IDS)) == len(IDS)


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_gold_case_is_valid_and_consistent(case, rules_rows):
    ClaimQuery(**case["query"])  # schema + role validation
    known = {r["rule_id"] for r in rules_rows}
    for key in ("must_include_rules", "allowed_rules", "forbidden_rules"):
        assert set(case[key]) <= known, f"{key} references unknown rule"
    assert not set(case["must_include_rules"]) & set(case["forbidden_rules"])
    by_id = {r["rule_id"]: r for r in rules_rows}
    days = case["query"].get("days_since_rejection")
    for rid, exp in case["expected_deadlines"].items():
        got = calculate_deadline(days, by_id[rid]["max_deadline_days"], by_id[rid]["day_type"], reference_date=REF_DATE)
        assert (got.days_remaining, got.is_expired) == (exp["days_remaining"], exp["is_expired"])


def _case_param(c):
    marks = []
    if c.get("known_matcher_gap"):
        marks.append(pytest.mark.xfail(strict=True, reason=c["known_matcher_gap"]))
    return pytest.param(c, id=c["case_id"], marks=marks)


@pytest.mark.parametrize("case", [_case_param(c) for c in CASES])
def test_phase2_rule_matcher_against_gold(case, fake_rules_db):
    q = case["query"]
    got = {r["rule_id"] for r in fetch_matching_rules("dsn", q["query"], q.get("rejection_code"))}
    assert set(case["must_include_rules"]) <= got, "missed a required rule"
    assert not set(case["forbidden_rules"]) & got, "applied a forbidden rule"
