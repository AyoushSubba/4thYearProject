from __future__ import annotations

import json
import time
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from src.database.pg_retriever import PostgresHybridRetriever
from src.rag.contracts import ClaimQuery, RejectionExplanation, TraceRecord
from src.rag.llm_client import LLMClient, build_llm
from src.rules.deadline_calculator import (
    DeadlineResult,
    calculate_deadline,
    fetch_matching_rules,
    init_rules_table,
)
from src.rules.validation_gate import apply_validation_gate


class Phase2State(TypedDict, total=False):
    claim_query: ClaimQuery
    matched_rules: list[dict[str, Any]]
    deadlines: list[DeadlineResult]
    retrieved_chunks: list[dict[str, Any]]
    response: RejectionExplanation
    gate_report: dict[str, Any]
    trace: TraceRecord


class Phase2RAGWorkflow:
    def __init__(
        self,
        retriever: PostgresHybridRetriever | None = None,
        llm: LLMClient | None = None,
    ) -> None:
        self.retriever = retriever or PostgresHybridRetriever()
        init_rules_table(self.retriever.dsn)
        self.llm = llm or build_llm()
        self.graph = self._build_graph()

    def _lookup_rules_node(self, state: Phase2State) -> Phase2State:
        cq = state["claim_query"]
        rules = fetch_matching_rules(
            self.retriever.dsn,
            query_text=cq.query,
            rejection_code=cq.rejection_code,
        )
        days = cq.days_since_rejection if cq.days_since_rejection is not None else 0
        deadlines = (
            [
                calculate_deadline(
                    days_since_event=cq.days_since_rejection,
                    max_deadline_days=r["max_deadline_days"],
                    day_type=r["day_type"],
                )
                for r in rules
            ]
            if cq.days_since_rejection is not None
            else []
        )
        return {**state, "matched_rules": rules, "deadlines": deadlines}

    def _retrieve_node(self, state: Phase2State) -> Phase2State:
        cq = state["claim_query"]
        chunks = self.retriever.search(
            query=cq.query,
            rejection_code=cq.rejection_code,
            top_k=5,
        )
        return {**state, "retrieved_chunks": chunks}

    def _generate_node(self, state: Phase2State) -> Phase2State:
        cq = state["claim_query"]
        chunks = state.get("retrieved_chunks", [])
        t0 = time.perf_counter()
        response, usage = self.llm.generate(cq, chunks)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        trace = TraceRecord(
            query=cq.query,
            retrieved_chunk_ids=[c["chunk_id"] for c in chunks],
            model_name=self.llm.model_name,
            latency_ms=latency_ms,
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            total_tokens=usage.get("total_tokens", 0),
        )
        return {**state, "response": response, "trace": trace}

    def _validate_gate_node(self, state: Phase2State) -> Phase2State:
        validated, gate_report = apply_validation_gate(
            response=state["response"],
            retrieved_chunks=state.get("retrieved_chunks", []),
            matched_rules=state.get("matched_rules", []),
            deadlines=state.get("deadlines", []),
        )
        return {**state, "response": validated, "gate_report": gate_report}

    def _build_graph(self):
        builder = StateGraph(Phase2State)
        builder.add_node("lookup_rules", self._lookup_rules_node)
        builder.add_node("retrieve_evidence", self._retrieve_node)
        builder.add_node("generate_explanation", self._generate_node)
        builder.add_node("validate_gate", self._validate_gate_node)

        builder.set_entry_point("lookup_rules")
        builder.add_edge("lookup_rules", "retrieve_evidence")
        builder.add_edge("retrieve_evidence", "generate_explanation")
        builder.add_edge("generate_explanation", "validate_gate")
        builder.add_edge("validate_gate", END)
        return builder.compile()

    def run(self, claim_query: ClaimQuery) -> tuple[RejectionExplanation, TraceRecord]:
        result = self.graph.invoke({"claim_query": claim_query})
        return result["response"], result["trace"]

    def run_with_evidence(
        self, claim_query: ClaimQuery
    ) -> tuple[RejectionExplanation, TraceRecord, list[dict[str, Any]]]:
        result = self.graph.invoke({"claim_query": claim_query})
        return result["response"], result["trace"], result.get("retrieved_chunks", [])


if __name__ == "__main__":
    wf = Phase2RAGWorkflow()
    sample = ClaimQuery(
        query=(
            "My AB-PMJAY claim was rejected after discharge due to missing documents, "
            "and the private hospital is demanding cash. What should I do and what is the deadline?"
        ),
        user_role="beneficiary",
        rejection_code="REJ DOC 01",
        hospital_type="private",
        days_since_rejection=3,
    )
    resp, trace = wf.run(sample)
    print(json.dumps(resp.model_dump(), indent=2, ensure_ascii=False))
    print("\nTrace:", trace.model_dump())
    