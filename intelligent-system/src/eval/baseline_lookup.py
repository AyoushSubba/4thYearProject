"""Side baseline: pure code-to-current-recourse table lookup (no retrieval, no LLM).

Per the programme brief, this is the simple domain baseline each phase is compared
against. It only answers when a rejection code is supplied and a rule row is keyed
to that code; everything else is an explicit abstention.

Run (no database needed; reads the same rules SQL the workflows use):
    python3 -m src.eval.baseline_lookup
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from src.eval.rules_loader import DEFAULT_RULES_SQL, load_active_rules
from src.rules.deadline_calculator import calculate_deadline

GOLD_FILE = Path("data/eval/gold_cases.json")


def baseline_lookup(
    rules: list[dict[str, Any]],
    rejection_code: str | None,
    days_since_rejection: int | None,
    reference_date: date | None = None,
) -> dict[str, Any]:
    code = (rejection_code or "").strip().upper()
    hits = [
        r for r in rules
        if r.get("rejection_code") and code and r["rejection_code"].upper() in code
    ]
    if not hits:
        return {"status": "no_match", "rule_ids": [], "recourse": [], "deadlines": {}}

    deadlines: dict[str, dict[str, Any]] = {}
    if days_since_rejection is not None:
        for r in hits:
            dl = calculate_deadline(
                days_since_event=days_since_rejection,
                max_deadline_days=r["max_deadline_days"],
                day_type=r["day_type"],
                reference_date=reference_date or date(2026, 1, 15),
            )
            deadlines[r["rule_id"]] = {"days_remaining": dl.days_remaining, "is_expired": dl.is_expired}
    return {
        "status": "matched",
        "rule_ids": [r["rule_id"] for r in hits],
        "recourse": [r["allowed_recourse"] for r in hits],
        "deadlines": deadlines,
    }


def score_baseline(cases: list[dict[str, Any]], rules: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    for c in cases:
        q = c["query"]
        out = baseline_lookup(rules, q.get("rejection_code"), q.get("days_since_rejection"))
        got = set(out["rule_ids"])
        must = set(c["must_include_rules"])
        forbidden = set(c["forbidden_rules"])
        expected_dl = c.get("expected_deadlines", {})
        rows.append({
            "case_id": c["case_id"],
            "stratum": c["stratum"],
            "rule_recall": (len(must & got) / len(must)) if must else None,
            "forbidden_hit": bool(forbidden & got),
            "deadline_correct": (all(out["deadlines"].get(k) == v for k, v in expected_dl.items())
                                 if expected_dl else None),
            "abstained": out["status"] == "no_match",
            "expected_abstain": c["expected_status"] == "insufficient_context",
        })

    def mean(xs: list[float]) -> float | None:
        return round(sum(xs) / len(xs), 3) if xs else None

    recalls = [r["rule_recall"] for r in rows if r["rule_recall"] is not None]
    dls = [1.0 if r["deadline_correct"] else 0.0 for r in rows if r["deadline_correct"] is not None]
    return {
        "baseline": "code_to_recourse_lookup",
        "n_cases": len(rows),
        "mean_rule_recall": mean(recalls),
        "forbidden_rule_rate": mean([1.0 if r["forbidden_hit"] else 0.0 for r in rows]),
        "deadline_correct_rate": mean(dls),
        "cases": rows,
    }


def main() -> None:
    gold = json.loads(GOLD_FILE.read_text(encoding="utf-8"))
    rules = load_active_rules(DEFAULT_RULES_SQL)
    print(json.dumps(score_baseline(gold["cases"], rules), indent=2))


if __name__ == "__main__":
    main()
