import json
from pathlib import Path
import pytest
from src.rag.contracts import ClaimQuery

GOLD_FILE = Path(__file__).resolve().parents[1] / "data/eval/gold_cases.json"
DATA = json.loads(GOLD_FILE.read_text(encoding="utf-8"))
CASES = DATA["cases"]


def test_legacy_gold_set_is_marked_not_valid_for_v2():
    assert DATA["meta"]["status"] == "legacy_v1_baseline_not_validated_for_rules_v2"


def test_case_ids_are_unique():
    ids = [c["case_id"] for c in CASES]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("case", CASES, ids=[c["case_id"] for c in CASES])
def test_legacy_case_queries_still_match_current_contract(case):
    query = ClaimQuery(**case["query"])
    assert query.user_role in {"beneficiary", "provider"}
