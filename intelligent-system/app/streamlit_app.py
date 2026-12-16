from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import streamlit as st
from openai import OpenAI

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.database.pg_retriever import PostgresHybridRetriever
from src.rag.contracts import ClaimQuery, RejectionExplanation
from src.rag.workflow import Phase1RAGWorkflow
from src.rag.workflow_phase2 import Phase2RAGWorkflow
from src.rag.workflow_phase3 import Phase3RAGWorkflow

st.set_page_config(
    page_title="AB-PMJAY Claim Rejection & Grievance Assistant",
    page_icon="🏥",
    layout="wide",
)


@st.cache_resource(show_spinner="Starting PostgreSQL retriever and loading embedding model...")
def get_workflows() -> dict[str, Any]:
    retriever = PostgresHybridRetriever()
    return {
        "Phase 3 (Bounded Agentic)": Phase3RAGWorkflow(retriever=retriever),
        "Phase 2 (Deterministic + Gate)": Phase2RAGWorkflow(retriever=retriever),
        "Phase 1 (Plain RAG)": Phase1RAGWorkflow(retriever=retriever),
    }


def _clean_title(title: str) -> str:
    title = re.sub(r"\s*\(PDF[^)]*\)", "", title, flags=re.IGNORECASE)
    title = re.sub(r"\bDownload\b", "", title, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", title).strip(" -–|") or "Policy Document"


def _format_clause(clause_id: str | None) -> str | None:
    if not clause_id:
        return None
    cleaned = clause_id.strip()
    if len(cleaned) <= 1 and cleaned.isalpha():
        return None
    return cleaned


def rewrite_standalone_query(
    user_text: str,
    messages: list[dict[str, Any]],
    workflow: Any,
) -> str:
    """Rewrite follow-ups into a standalone query using the LLM (no-op on Turn 1)."""
    recent = messages[-4:]
    if not recent:
        return user_text

    history_lines = []
    for m in recent:
        if m["role"] == "user":
            history_lines.append(f"User: {m['content']}")
        else:
            history_lines.append(f"Assistant: {m['response'].explanation[:250]}")

    llm = getattr(workflow, "llm", None)
    if not llm or not getattr(llm, "api_key", None):
        return user_text

    try:
        client = OpenAI(base_url=llm.base_url, api_key=llm.api_key)
        resp = client.chat.completions.create(
            model=llm.model_name,
            temperature=0.0,
            max_tokens=120,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Rewrite the user's latest message into a single self-contained question "
                        "for an AB-PMJAY policy search. Resolve pronouns using the chat history "
                        "ONLY if the latest message is a follow-up. If it is a new topic, return "
                        "only the new question unchanged. Output ONLY the rewritten question."
                    ),
                },
                {
                    "role": "user",
                    "content": "Chat history:\n" + "\n".join(history_lines) + f"\n\nLatest message: {user_text}",
                },
            ],
        )
        rewritten = (resp.choices[0].message.content or "").strip()
        return rewritten or user_text
    except Exception:
        return user_text


def render_citations(citations: list[Any], chunks: list[dict[str, Any]] | None = None) -> None:
    if not citations:
        return

    chunk_map = {c.get("chunk_id"): c for c in (chunks or []) if isinstance(c, dict)}
    st.markdown(f"**Grounded Policy Citations ({len(citations)})**")

    for idx, cit in enumerate(citations, start=1):
        title = _clean_title(cit.source_title)
        clause = _format_clause(cit.clause_id)
        meta_parts = [f"Page {cit.page_number}"]
        if clause:
            meta_parts.append(f"Clause {clause}")
        if cit.effective_date and str(cit.effective_date).lower() not in {"none", "unknown"}:
            meta_parts.append(f"Effective {cit.effective_date}")

        header = f"[{idx}] {title} — {' · '.join(meta_parts)}"
        matched_chunk = chunk_map.get(cit.chunk_id, {})

        with st.expander(header, expanded=False):
            excerpt = matched_chunk.get("content")
            if excerpt:
                st.markdown(f"> {excerpt.strip()}")
            else:
                st.caption("Excerpt unavailable in trace.")

            footer_parts = [f"Status: {cit.status or 'current'}", f"Ref: `{cit.chunk_id}`"]
            url = matched_chunk.get("url")
            if url:
                st.markdown(f"[Open source PDF]({url})  \n" + " · ".join(footer_parts))
            else:
                st.caption(" · ".join(footer_parts))


def render_assistant_response(
    resp: RejectionExplanation,
    trace: Any = None,
    chunks: list[dict[str, Any]] | None = None,
) -> None:
    if resp.status == "insufficient_context":
        st.warning("Insufficient policy evidence in the current index to give a definitive rule.")

    st.markdown(resp.explanation)

    col1, col2 = st.columns(2)
    with col1:
        with st.container(border=True):
            st.markdown("**Applicable Deadlines**")
            st.write(resp.deadline_guidance)
    with col2:
        with st.container(border=True):
            st.markdown("**Suggested Next Step**")
            st.write(resp.suggested_next_step)

    if resp.beneficiary_protection_note:
        st.info(f"**Beneficiary Protection:** {resp.beneficiary_protection_note}")

    render_citations(resp.citations, chunks)

    if trace is not None:
        trace_dict = trace.model_dump() if hasattr(trace, "model_dump") else trace
        with st.expander("Observability Trace", expanded=False):
            st.json(trace_dict)


def main() -> None:
    st.title("AB-PMJAY Claim Rejection & Grievance Assistant")
    st.caption("Grounded policy explanations, valid recourse steps, and citations from AB-PMJAY documents.")

    workflows = get_workflows()

    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "pending_prompt" not in st.session_state:
        st.session_state.pending_prompt = None

    with st.sidebar:
        selected_phase = st.radio("Workflow Mode", list(workflows.keys()), index=0)
        workflow = workflows[selected_phase]

        st.subheader("System Status")
        retriever = getattr(workflow, "retriever", None)
        if retriever and hasattr(retriever, "count_chunks"):
            try:
                st.metric("Indexed Chunks", f"{retriever.count_chunks():,}")
            except Exception:
                pass

        st.divider()
        st.subheader("Claim Context (Optional)")
        user_role = st.selectbox(
            "Whose rights are involved?",
            options=["beneficiary", "provider"],
            index=0,
            help="Choose beneficiary for patient grievance rights, or provider for hospital-side claim appeal rights. This is not simply the identity of the person typing.",
        )
        rejection_code = st.text_input(
            "Rejection / Error Code",
            placeholder="e.g. REJ DOC 01",
        ).strip() or None
        hospital_type = st.selectbox(
            "Hospital Type",
            options=["Unspecified", "Public", "Private"],
            index=0,
        )
        st.caption("For Phase 2/3, enter the date/time for the event that starts the applicable rule. Leave blank if unknown.")
        anchor_options = {
            "discharge": "Discharge date/time",
            "grievance_registered": "Grievance registration date/time",
            "dgno_decision": "DGNO decision date/time",
            "dgrc_decision": "DGRC decision date/time",
            "sgrc_decision": "SGRC decision date/time",
            "claim_rejection_intimated": "Claim rejection notice to hospital date/time",
            "dgc_decision": "DGC decision date/time",
            "dgc_or_sgc_direction": "DGC/SGC payment direction date/time",
            "claim_documents_accessible": "Claim documents accessible date/time",
            "preauth_request_raised": "Pre-authorisation request date/time",
        }
        event_dates = {}
        with st.expander("Deadline event dates (optional)"):
            for event_key, label in anchor_options.items():
                left, right = st.columns(2)
                chosen_date = left.date_input(f"{label} — date", value=None, key=f"event_date_{event_key}")
                chosen_time = right.time_input(f"{label} — time", value=None, key=f"event_time_{event_key}")
                if chosen_date is not None and chosen_time is not None:
                    from datetime import datetime
                    from zoneinfo import ZoneInfo
                    event_dates[event_key] = datetime.combine(chosen_date, chosen_time, tzinfo=ZoneInfo("Asia/Kolkata"))
        days_since_rejection = st.number_input("Days Since Rejection (Phase 1 legacy context)", min_value=0, max_value=3650, value=3, step=1)

        st.divider()
        st.subheader("Quick Demo Questions")
        if st.button("Hospital demanding cash", use_container_width=True):
            st.session_state.pending_prompt = (
                "My AB-PMJAY claim was rejected and the hospital is demanding cash payment. "
                "What protection and grievance recourse do I have?"
            )
        if st.button("Pre-auth rejected", use_container_width=True):
            st.session_state.pending_prompt = (
                "Our pre-authorisation request was delayed or rejected. "
                "What are the deemed approval rules, reasons, and next steps?"
            )
        if st.button("Insufficient info test", use_container_width=True):
            st.session_state.pending_prompt = (
                "Can I appeal a rejected dental cosmetic implant claim under PM-JAY?"
            )
        if st.button("Clear Conversation", use_container_width=True):
            st.session_state.messages = []
            st.session_state.pending_prompt = None
            st.rerun()

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            if msg["role"] == "user":
                st.write(msg["content"])
            else:
                render_assistant_response(msg["response"], msg.get("trace"), msg.get("chunks"))

    chat_input = st.chat_input("Ask about your claim rejection or a follow-up question...")
    user_prompt = chat_input or st.session_state.pending_prompt
    st.session_state.pending_prompt = None

    if not user_prompt:
        return

    with st.chat_message("user"):
        st.write(user_prompt)

    retrieval_query = rewrite_standalone_query(user_prompt, st.session_state.messages, workflow)
    st.session_state.messages.append({"role": "user", "content": user_prompt})

    claim_query = ClaimQuery(
        query=retrieval_query,
        user_role=user_role,
        rejection_code=rejection_code,
        hospital_type=None if hospital_type == "Unspecified" else hospital_type.lower(),
        days_since_rejection=int(days_since_rejection),
        event_dates=event_dates,
    )

    with st.chat_message("assistant"):
        with st.spinner("Searching AB-PMJAY policy corpus and generating grounded answer..."):
            if hasattr(workflow, "run_with_evidence"):
                resp, trace, chunks = workflow.run_with_evidence(claim_query)
            else:
                resp, trace = workflow.run(claim_query)
                chunks = []
        render_assistant_response(resp, trace, chunks)

    st.session_state.messages.append(
        {"role": "assistant", "response": resp, "trace": trace, "chunks": chunks}
    )


if __name__ == "__main__":
    main()
    