from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.database.pg_retriever import PostgresHybridRetriever
from src.rag.contracts import ClaimQuery
from src.rag.workflow import Phase1RAGWorkflow
from src.rag.workflow_phase2 import Phase2RAGWorkflow
from src.rag.workflow_phase3 import Phase3RAGWorkflow

GOLD_FILE = Path("data/eval/gold_cases.json")


def evaluate_phase(name: str, wf: Any, cases: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    for item in cases:
        cid = item["case_id"]
        print(f"  [{name}] Running {cid}...", flush=True)
        cq = ClaimQuery(**item["query"])
        resp, trace = wf.run(cq)

        retrieved_ids = set(trace.retrieved_chunk_ids)
        citations_valid = all(c.chunk_id in retrieved_ids for c in resp.citations)
        status_match = resp.status == item["expected_status"]

        rows.append(
            {
                "case_id": cid,
                "stratum": item["stratum"],
                "status": resp.status,
                "expected_status": item["expected_status"],
                "status_match": status_match,
                "num_citations": len(resp.citations),
                "citations_valid": citations_valid,
                "latency_ms": trace.latency_ms,
                "total_tokens": trace.total_tokens,
            }
        )

    n = len(rows)
    return {
        "phase": name,
        "cases_total": n,
        "status_accuracy": round(sum(r["status_match"] for r in rows) / n, 3),
        "citation_validity_rate": round(sum(r["citations_valid"] for r in rows) / n, 3),
        "avg_latency_ms": round(sum(r["latency_ms"] for r in rows) / n, 2),
        "avg_total_tokens": round(sum(r["total_tokens"] for r in rows) / n, 1),
        "cases": rows,
    }


def main() -> None:
    cases = json.loads(GOLD_FILE.read_text(encoding="utf-8"))["cases"]
    retriever = PostgresHybridRetriever()

    summary = {
        "phase_1": evaluate_phase("Phase 1", Phase1RAGWorkflow(retriever=retriever), cases),
        "phase_2": evaluate_phase("Phase 2", Phase2RAGWorkflow(retriever=retriever), cases),
        "phase_3": evaluate_phase("Phase 3", Phase3RAGWorkflow(retriever=retriever), cases),
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
    