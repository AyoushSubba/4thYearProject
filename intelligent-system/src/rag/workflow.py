from __future__ import annotations

import json
import time
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from src.database.pg_retriever import PostgresHybridRetriever
from src.rag.contracts import ClaimQuery, RejectionExplanation, TraceRecord
from src.rag.llm_client import LLMClient, build_llm


class RAGState(TypedDict, total=False):
    claim_query: ClaimQuery
    retrieved_chunks: list[dict[str, Any]]
    response: RejectionExplanation
    trace: TraceRecord


class Phase1RAGWorkflow:
    def __init__(
        self,
        retriever: PostgresHybridRetriever | None = None,
        llm: LLMClient | None = None,
    ) -> None:
        self.retriever = retriever or PostgresHybridRetriever()
        self.llm = llm or build_llm()
        self.graph = self._build_graph()

    def run_with_evidence(
        self, claim_query: ClaimQuery
    ) -> tuple[RejectionExplanation, TraceRecord, list[dict[str, Any]]]:
        result = self.graph.invoke({"claim_query": claim_query})
        return result["response"], result["trace"], result.get("retrieved_chunks", [])
    
    def _retrieve_node(self, state: RAGState) -> RAGState:
        cq = state["claim_query"]
        chunks = self.retriever.search(
            query=cq.query,
            rejection_code=cq.rejection_code,
            top_k=5,
        )
        return {**state, "retrieved_chunks": chunks}

    def _generate_node(self, state: RAGState) -> RAGState:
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

    def _build_graph(self):
        builder = StateGraph(RAGState)
        builder.add_node("retrieve_evidence", self._retrieve_node)
        builder.add_node("generate_explanation", self._generate_node)
        builder.set_entry_point("retrieve_evidence")
        builder.add_edge("retrieve_evidence", "generate_explanation")
        builder.add_edge("generate_explanation", END)
        return builder.compile()

    def run(self, claim_query: ClaimQuery) -> tuple[RejectionExplanation, TraceRecord]:
        result = self.graph.invoke({"claim_query": claim_query})
        return result["response"], result["trace"]


if __name__ == "__main__":
    wf = Phase1RAGWorkflow()
    sample = ClaimQuery(
        query="Our claim was rejected due to missing documents and the hospital is asking the patient to pay. What should we do?",
        user_role="beneficiary",
    )
    resp, trace = wf.run(sample)
    print(json.dumps(resp.model_dump(), indent=2, ensure_ascii=False))
    print("\nTrace:", trace.model_dump())