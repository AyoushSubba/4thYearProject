from __future__ import annotations

import json
from typing import Any

from src.database.pg_retriever import PostgresHybridRetriever
from src.rag.contracts import ClaimQuery
from src.rag.workflow import Phase1RAGWorkflow
from src.rag.workflow_phase2 import Phase2RAGWorkflow

EVAL_CASES: list[dict[str, Any]] = [
    {
        "case_id": "CASE-01",
        "stratum": "grievance_out_of_pocket",
        "expect_deterministic_deadline": True,
        "query": ClaimQuery(
            query=(
                "My AB-PMJAY claim was rejected after discharge due to missing documents, "
                "and the private hospital is demanding cash. What protection and recourse do I have?"
            ),
            user_role="beneficiary",
            rejection_code="REJ DOC 01",
            hospital_type="private",
            days_since_rejection=3,
        ),
    },
    {
        "case_id": "CASE-02",
        "stratum": "reconsideration_appeal",
        "expect_deterministic_deadline": True,
        "query": ClaimQuery(
            query=(
                "Our AB-PMJAY grievance was resolved unsatisfactorily by the DGNO. "
                "How can we appeal or reopen it with the SGNO / GRC and within how many days?"
            ),
            user_role="provider",
            hospital_type="private",
            days_since_rejection=10,
        ),
    },
    {
        "case_id": "CASE-03",
        "stratum": "pre_auth_delay",
        "expect_deterministic_deadline": False,
        "query": ClaimQuery(
            query=(
                "Our pre-authorisation request was delayed and rejected. "
                "What are the deemed approval rules and next steps?"
            ),
            user_role="provider",
            hospital_type="private",
            days_since_rejection=1,
        ),
    },
    {
        "case_id": "CASE-04",
        "stratum": "insufficient_evidence",
        "expect_deterministic_deadline": False,
        "query": ClaimQuery(
            query="Can I appeal a rejected cosmetic dental implant claim under AB-PMJAY?",
            user_role="beneficiary",
            days_since_rejection=5,
        ),
    },
    {
        "case_id": "CASE-05",
        "stratum": "non_rejection_control",
        "expect_deterministic_deadline": False,
        "query": ClaimQuery(
            query="What documents are required for a beneficiary to avail treatment under AB-PMJAY?",
            user_role="beneficiary",
            days_since_rejection=3,
        ),
    },
]


def _evaluate_workflow(name: str, wf: Any) -> dict[str, Any]:
    results = []
    answered = 0
    valid_citation_cases = 0
    deterministic_deadline_hits = 0

    for item in EVAL_CASES:
        print(f"  [{name}] Running {item['case_id']}...", flush=True)
        cq = item["query"]
        resp, trace = wf.run(cq)
        print(f"  [{name}] Done {item['case_id']} ({trace.latency_ms} ms)", flush=True)
        retrieved_ids = set(trace.retrieved_chunk_ids)
        citations_valid = all(c.chunk_id in retrieved_ids for c in resp.citations)
        has_calc_deadline = "day(s) remaining" in resp.deadline_guidance or "Deadline passed" in resp.deadline_guidance

        if resp.status == "answered":
            answered += 1
        if citations_valid:
            valid_citation_cases += 1
        if item["expect_deterministic_deadline"] and has_calc_deadline:
            deterministic_deadline_hits += 1

        results.append(
            {
                "case_id": item["case_id"],
                "stratum": item["stratum"],
                "status": resp.status,
                "num_citations": len(resp.citations),
                "citations_valid": citations_valid,
                "has_deterministic_deadline": has_calc_deadline,
                "latency_ms": trace.latency_ms,
                "total_tokens": trace.total_tokens,
                "explanation_preview": resp.explanation[:140],
            }
        )

    expected_dl_total = sum(1 for c in EVAL_CASES if c["expect_deterministic_deadline"])
    return {
        "workflow": name,
        "total_cases": len(EVAL_CASES),
        "answered_count": answered,
        "citation_validity_rate": round(valid_citation_cases / len(EVAL_CASES), 3),
        "deterministic_deadline_rate": round(deterministic_deadline_hits / expected_dl_total, 3),
        "avg_latency_ms": round(sum(r["latency_ms"] for r in results) / len(results), 2),
        "avg_total_tokens": round(sum(r["total_tokens"] for r in results) / len(results), 1),
        "cases": results,
    }


def main() -> None:
    retriever = PostgresHybridRetriever()
    p1 = Phase1RAGWorkflow(retriever=retriever)
    p2 = Phase2RAGWorkflow(retriever=retriever)

    summary = {
        "phase_1": _evaluate_workflow("Phase 1 (Plain RAG)", p1),
        "phase_2": _evaluate_workflow("Phase 2 (Deterministic Rules + Validation Gate)", p2),
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()