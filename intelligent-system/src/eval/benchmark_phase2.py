from __future__ import annotations

import json
from src.rag.contracts import ClaimQuery
from src.rag.workflow_phase2 import Phase2RAGWorkflow

CASES = [
    ("CASE-01", "grievance_out_of_pocket", ClaimQuery(
        query="My AB-PMJAY claim was rejected after discharge due to missing documents, and the private hospital is demanding cash. What should I do?",
        user_role="beneficiary", rejection_code="REJ DOC 01", hospital_type="private", days_since_rejection=3,
    )),
    ("CASE-02", "appeal_window_30d", ClaimQuery(
        query="Our AB-PMJAY grievance was resolved unsatisfactorily by DGNO. How do we appeal to SGNO/GRC and what is the deadline?",
        user_role="hospital_coordinator", hospital_type="private", days_since_rejection=10,
    )),
    ("CASE-03", "expired_deadline_check", ClaimQuery(
        query="Our claim was rejected for missing documents 10 days ago. Can we still submit physical documents?",
        user_role="hospital_coordinator", rejection_code="REJ DOC 01", days_since_rejection=10,
    )),
    ("CASE-04", "non_rejection_control", ClaimQuery(
        query="What documents are required for a beneficiary to avail treatment under AB-PMJAY?",
        user_role="beneficiary", days_since_rejection=3,
    )),
]


def main() -> None:
    wf = Phase2RAGWorkflow()
    results = []
    for case_id, stratum, cq in CASES:
        resp, trace = wf.run(cq)
        results.append({
            "case_id": case_id,
            "stratum": stratum,
            "phase": resp.phase,
            "status": resp.status,
            "num_citations": len(resp.citations),
            "citations_valid": all(c.chunk_id in set(trace.retrieved_chunk_ids) for c in resp.citations),
            "deadline_guidance": resp.deadline_guidance,
            "latency_ms": trace.latency_ms,
        })
    print(json.dumps({"model": wf.llm.model_name, "cases": results}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()