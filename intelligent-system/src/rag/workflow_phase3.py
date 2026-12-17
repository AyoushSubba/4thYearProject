from __future__ import annotations

import json
import time
from datetime import time as datetime_time
from typing import Any, Literal, TypedDict

from langgraph.graph import END, StateGraph
from openai import OpenAI

from src.database.pg_retriever import PostgresHybridRetriever
from src.rag.contracts import ClaimQuery, RejectionExplanation, TraceRecord
from src.rag.llm_client import LLMClient, build_llm
from src.rules.deadline_calculator import (
    RuleDeadlineResult,
    calculate_rule_deadline,
    fetch_matching_rules,
    init_rules_table,
)
from src.rules.validation_gate import apply_validation_gate


class Phase3State(TypedDict, total=False):
    claim_query: ClaimQuery
    search_query: str
    retry_count: int
    matched_rules: list[dict[str, Any]]
    deadlines: list[RuleDeadlineResult]
    deadline_warnings: list[str]
    retrieved_chunks: list[dict[str, Any]]
    response: RejectionExplanation
    gate_report: dict[str, Any]
    trace: TraceRecord


class Phase3RAGWorkflow:
    def __init__(
        self,
        retriever: PostgresHybridRetriever | None = None,
        llm: LLMClient | None = None,
        max_retries: int = 1,
    ) -> None:
        self.retriever = retriever or PostgresHybridRetriever()
        init_rules_table(self.retriever.dsn)
        self.llm = llm or build_llm()
        self.max_retries = max_retries
        self.graph = self._build_graph()

    @staticmethod
    def _is_date_only_midnight(event_at: Any) -> bool:
        """Identify midnight timestamps produced from date-only intake values."""
        return (
            getattr(event_at, "tzinfo", None) is not None
            and event_at.timetz().replace(tzinfo=None) == datetime_time.min
        )

    def _lookup_rules_node(self, state: Phase3State) -> Phase3State:
        cq = state["claim_query"]

        rules = fetch_matching_rules(
            self.retriever.dsn,
            query_text=cq.query,
            rejection_code=cq.rejection_code,
            user_role=cq.user_role,
        )

        deadlines: list[RuleDeadlineResult] = []
        deadline_warnings: list[str] = []

        for rule in rules:
            anchor = rule.get("anchor_event")
            anchor_time = cq.event_dates.get(anchor)

            if (
                anchor_time is None
                or rule.get("deadline_value") is None
                or rule.get("verification_status") != "verified_in_corpus"
            ):
                continue

            unit = rule.get("deadline_unit")

            # Intake currently collects dates, not times. Do not invent a
            # midnight event time for an hours-based deadline.
            if unit == "hours" and self._is_date_only_midnight(anchor_time):
                deadline_warnings.append(
                    f"{rule.get('rule_id')}: the event date is known, "
                    "but its time was not collected; the hours-based "
                    "deadline was not calculated."
                )
                continue

            try:
                deadlines.append(calculate_rule_deadline(rule, anchor_time))
            except (ValueError, TypeError, KeyError) as exc:
                deadline_warnings.append(
                    f"{rule.get('rule_id')}: deadline not calculated ({exc})."
                )

        return {
            **state,
            "search_query": cq.query,
            "retry_count": 0,
            "matched_rules": rules,
            "deadlines": deadlines,
            "deadline_warnings": deadline_warnings,
        }

    def _retrieve_node(self, state: Phase3State) -> Phase3State:
        cq = state["claim_query"]
        query_to_run = state.get("search_query") or cq.query

        new_chunks = self.retriever.search(
            query=query_to_run,
            rejection_code=cq.rejection_code,
            top_k=5,
        )

        existing = state.get("retrieved_chunks", [])
        seen_ids = {chunk["chunk_id"] for chunk in existing}
        merged = list(existing)

        for chunk in new_chunks:
            if chunk["chunk_id"] not in seen_ids:
                merged.append(chunk)
                seen_ids.add(chunk["chunk_id"])

        return {**state, "retrieved_chunks": merged[:8]}

    def _generate_node(self, state: Phase3State) -> Phase3State:
        cq = state["claim_query"]
        chunks = state.get("retrieved_chunks", [])

        started = time.perf_counter()
        response, usage = self.llm.generate(cq, chunks)
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)

        previous_trace = state.get("trace")
        previous_latency = previous_trace.latency_ms if previous_trace else 0.0
        previous_prompt = previous_trace.prompt_tokens if previous_trace else 0
        previous_completion = (
            previous_trace.completion_tokens if previous_trace else 0
        )
        previous_total = previous_trace.total_tokens if previous_trace else 0

        trace = TraceRecord(
            query=cq.query,
            retrieved_chunk_ids=[chunk["chunk_id"] for chunk in chunks],
            model_name=self.llm.model_name,
            latency_ms=round(previous_latency + latency_ms, 2),
            prompt_tokens=previous_prompt + usage.get("prompt_tokens", 0),
            completion_tokens=(
                previous_completion + usage.get("completion_tokens", 0)
            ),
            total_tokens=previous_total + usage.get("total_tokens", 0),
        )

        return {**state, "response": response, "trace": trace}

    def _should_retry(
        self, state: Phase3State
    ) -> Literal["rewrite_query", "validate_gate"]:
        response = state["response"]
        retries = state.get("retry_count", 0)
        has_rules = bool(state.get("matched_rules"))
        no_citations = len(response.citations) == 0
        no_chunks = len(state.get("retrieved_chunks", [])) == 0

        needs_retry = (has_rules and no_citations) or no_chunks

        if needs_retry and retries < self.max_retries:
            return "rewrite_query"

        return "validate_gate"

    def _rewrite_query_node(self, state: Phase3State) -> Phase3State:
        cq = state["claim_query"]
        rewritten = (
            f"{cq.query} AB-PMJAY NHA guidelines grievance claim SOP HBP beneficiary"
        )

        api_key = getattr(self.llm, "api_key", None)
        base_url = getattr(self.llm, "base_url", None)

        if api_key and base_url:
            try:
                client = OpenAI(base_url=base_url, api_key=api_key)
                response = client.chat.completions.create(
                    model=self.llm.model_name,
                    temperature=0.0,
                    max_tokens=80,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "The initial AB-PMJAY policy search returned "
                                "insufficient evidence. Rewrite the question into "
                                "a concise keyword-rich search query using official "
                                "terms such as Grievance Redressal, DGNO, DGRC, "
                                "SGRC, HBP package, and Claims SOP. Output ONLY "
                                "the query."
                            ),
                        },
                        {"role": "user", "content": cq.query},
                    ],
                )
                candidate = (response.choices[0].message.content or "").strip()
                if candidate:
                    rewritten = candidate
            except Exception:
                pass

        return {
            **state,
            "search_query": rewritten,
            "retry_count": state.get("retry_count", 0) + 1,
        }

    def _validate_gate_node(self, state: Phase3State) -> Phase3State:
        validated, gate_report = apply_validation_gate(
            response=state["response"],
            retrieved_chunks=state.get("retrieved_chunks", []),
            matched_rules=state.get("matched_rules", []),
            deadlines=state.get("deadlines", []),
        )

        validated = validated.model_copy(
            update={"phase": "phase_3_bounded_agentic"}
        )

        gate_report["corrective_retries_used"] = state.get("retry_count", 0)
        gate_report["final_search_query"] = state.get("search_query")
        gate_report["deadline_warnings"] = state.get("deadline_warnings", [])

        return {
            **state,
            "response": validated,
            "gate_report": gate_report,
        }

    def _build_graph(self):
        builder = StateGraph(Phase3State)

        builder.add_node("lookup_rules", self._lookup_rules_node)
        builder.add_node("retrieve_evidence", self._retrieve_node)
        builder.add_node("generate_explanation", self._generate_node)
        builder.add_node("rewrite_query", self._rewrite_query_node)
        builder.add_node("validate_gate", self._validate_gate_node)

        builder.set_entry_point("lookup_rules")
        builder.add_edge("lookup_rules", "retrieve_evidence")
        builder.add_edge("retrieve_evidence", "generate_explanation")

        builder.add_conditional_edges(
            "generate_explanation",
            self._should_retry,
            {
                "rewrite_query": "rewrite_query",
                "validate_gate": "validate_gate",
            },
        )

        builder.add_edge("rewrite_query", "retrieve_evidence")
        builder.add_edge("validate_gate", END)

        return builder.compile()

    def run(
        self, claim_query: ClaimQuery
    ) -> tuple[RejectionExplanation, TraceRecord]:
        result = self.graph.invoke({"claim_query": claim_query})
        return result["response"], result["trace"]

    def run_with_evidence(
        self, claim_query: ClaimQuery
    ) -> tuple[RejectionExplanation, TraceRecord, list[dict[str, Any]]]:
        result = self.graph.invoke({"claim_query": claim_query})
        return (
            result["response"],
            result["trace"],
            result.get("retrieved_chunks", []),
        )


if __name__ == "__main__":
    workflow = Phase3RAGWorkflow()
    sample = ClaimQuery(
        query=(
            "What happens if a hospital asks for money after discharge "
            "or refuses cashless treatment?"
        ),
        user_role="beneficiary",
        hospital_type="private",
        days_since_rejection=2,
    )
    response, trace = workflow.run(sample)
    print(json.dumps(response.model_dump(), indent=2, ensure_ascii=False))
