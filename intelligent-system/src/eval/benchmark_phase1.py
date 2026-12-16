from __future__ import annotations

import json
from pathlib import Path

from src.rag.contracts import ClaimQuery
from src.rag.workflow import Phase1RAGWorkflow

REPORT_FILE = Path("data/processed/phase1_eval_report.json")

BENCHMARK_CASES = [
    {
        "case_id": "CASE-01",
        "stratum": "grievance_out_of_pocket",
        "query": "Our claim was rejected and the hospital is demanding cash payment from the patient. What is the grievance process and turnaround time?",
        "user_role": "beneficiary",
    },
    {
        "case_id": "CASE-02",
        "stratum": "reconsideration_appeal",
        "query": "What is the process for reconsideration of a rejected claim under AB-PMJAY?",
        "user_role": "provider",
    },
    {
        "case_id": "CASE-03",
        "stratum": "pre_auth_delay",
        "query": "What happens if pre-authorisation is rejected or delayed during hospitalisation?",
        "user_role": "provider",
    },
    {
        "case_id": "CASE-04",
        "stratum": "insufficient_evidence",
        "query": "My claim was rejected yesterday. Tell me the exact deadline.",
        "user_role": "beneficiary",
    },
]


def run_evaluation() -> None:
    wf = Phase1RAGWorkflow()
    results = []

    with wf.retriever._connect() as conn:
        valid_ids = {
            row[0] for row in conn.execute("SELECT chunk_id FROM policy_chunks").fetchall()
        }

    for case in BENCHMARK_CASES:
        cq = ClaimQuery(query=case["query"], user_role=case["user_role"])
        resp, trace = wf.run(cq)
        cited_ids = [c.chunk_id for c in resp.citations]
        citations_valid = all(cid in valid_ids for cid in cited_ids)

        results.append(
            {
                "case_id": case["case_id"],
                "stratum": case["stratum"],
                "status": resp.status,
                "num_citations": len(cited_ids),
                "citations_valid": citations_valid,
                "latency_ms": trace.latency_ms,
                "total_tokens": trace.total_tokens,
                "explanation_preview": resp.explanation[:180],
            }
        )

    summary = {
        "model": wf.llm.model_name,
        "total_cases": len(results),
        "answered_count": sum(1 for r in results if r["status"] == "answered"),
        "citation_validity_rate": round(
            sum(1 for r in results if r["citations_valid"]) / max(len(results), 1), 3
        ),
        "avg_latency_ms": round(
            sum(r["latency_ms"] for r in results) / max(len(results), 1), 2
        ),
        "cases": results,
    }

    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    run_evaluation()