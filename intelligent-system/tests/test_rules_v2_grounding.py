"""Every v2 rule must trace to a real chunk in the crawled corpus.

Set PMJAY_CHUNKS to point at chunks.jsonl if it is not at data/processed/chunks.jsonl.
The corpus checks are skipped (not failed) when the file is absent, so the structural
tests still run anywhere.
"""
import json
import os
import re
from pathlib import Path

import pytest

from src.eval.rules_loader import load_rules_sqlite

V2_SQL = Path(__file__).resolve().parents[1] / "src/database/phase2_rules_v2.sql"
CHUNKS = Path(os.getenv("PMJAY_CHUNKS", "data/processed/chunks.jsonl"))


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\u2019", "'")).lower()


@pytest.fixture(scope="module")
def v2_rules():
    conn = load_rules_sqlite(V2_SQL)
    cur = conn.execute("SELECT * FROM deterministic_rules_v2")
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


@pytest.fixture(scope="module")
def chunk_index():
    if not CHUNKS.exists():
        pytest.skip(f"{CHUNKS} not found")
    idx = {}
    with CHUNKS.open(encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            idx[r["chunk_id"]] = r
    return idx


def test_rule_ids_unique(v2_rules):
    ids = [r["rule_id"] for r in v2_rules]
    assert len(ids) == len(set(ids))


def test_deadline_has_unit_and_anchor(v2_rules):
    for r in v2_rules:
        if r["deadline_value"] is not None:
            assert r["deadline_unit"], r["rule_id"]
            assert r["anchor_event"], r["rule_id"]


def test_escalation_targets_exist(v2_rules):
    ids = {r["rule_id"] for r in v2_rules}
    for r in v2_rules:
        if r["escalates_to_rule_id"]:
            assert r["escalates_to_rule_id"] in ids, r["rule_id"]


def test_needs_review_rules_explain_why(v2_rules):
    for r in v2_rules:
        if r["verification_status"] == "needs_review":
            assert r["notes"], f'{r["rule_id"]} needs_review without a note'


def test_old_claims_sop_is_not_cited_for_claim_timelines(v2_rules):
    """The old 7-day rule was cited to the Document & Claims SOP, which has no such clause."""
    for r in v2_rules:
        assert "Document & Claims SOP" not in r["source_title"], r["rule_id"]


def test_every_rule_is_grounded_in_corpus(v2_rules, chunk_index):
    for r in v2_rules:
        ch = chunk_index.get(r["source_chunk_id"])
        assert ch is not None, f'{r["rule_id"]}: chunk {r["source_chunk_id"]} not in corpus'
        assert int(ch["page_number"]) == r["source_page"], r["rule_id"]
        assert _norm(r["source_check"]) in _norm(ch["content"]), f'{r["rule_id"]}: source phrase not in chunk'
