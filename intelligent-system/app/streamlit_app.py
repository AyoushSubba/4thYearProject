from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.rag.contracts import ClaimQuery
from src.rag.workflow import Phase1RAGWorkflow

st.set_page_config(
    page_title="AB-PMJAY Claim Rejection & Grievance Assistant",
    page_icon="🏥",
    layout="wide",
)

SAMPLE_PROMPTS = {
    "Hospital demanding cash": "Our claim was rejected and the hospital is demanding Rs 25,000 cash. What is the grievance process?",
    "Pre-auth rejected": "What happens if a pre-authorisation request is rejected or delayed during hospitalisation?",
    "Insufficient info test": "My claim was rejected yesterday. Tell me the exact deadline.",
}


@st.cache_resource
def load_system() -> tuple[Phase1RAGWorkflow, int]:
    wf = Phase1RAGWorkflow()
    with wf.retriever._connect() as conn:
        chunk_count = conn.execute("SELECT COUNT(*) FROM policy_chunks").fetchone()[0]
    return wf, int(chunk_count)


wf, chunk_count = load_system()

if "messages" not in st.session_state:
    st.session_state.messages = []

# --- Sidebar: Case Context & Controls ---
with st.sidebar:
    st.header("System Status")
    st.markdown("**Phase:** `Phase 1 (Plain RAG)`")
    st.markdown(f"**LLM:** `{wf.llm.model_name}`")
    st.markdown("**Vector DB:** `PostgreSQL + pgvector`")
    st.markdown(f"**Indexed Chunks:** `{chunk_count:,}`")

    st.divider()
    st.subheader("Claim Context (Optional)")
    user_role = st.selectbox("Who is asking?", ["beneficiary", "assistor"])
    rejection_code = st.text_input("Rejection / Error Code", placeholder="e.g., REJ-DOC-01")
    hospital_type = st.selectbox(
        "Hospital Type",
        [None, "private", "public"],
        format_func=lambda x: "Unspecified" if x is None else x.capitalize(),
    )
    days_elapsed = st.number_input("Days Since Rejection", min_value=0, max_value=365, value=3)

    st.divider()
    st.subheader("Quick Demo Questions")
    demo_prompt = None
    for label, text in SAMPLE_PROMPTS.items():
        if st.button(label, use_container_width=True):
            demo_prompt = text

    if st.button("Clear Conversation", type="secondary", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

# --- Header ---
st.title("AB-PMJAY Claim Rejection & Grievance Assistant")
st.caption("Ask about a rejected claim, then ask follow-up questions about deadlines, appeals, or next steps.")


def render_assistant_card(resp, trace) -> None:
    if resp.status == "answered":
        st.success("Status: **Answered from Retrieved Policy Evidence**")
    else:
        st.warning("Status: **Insufficient Context** — Abstaining rather than guessing unsupported rules")

    m1, m2, m3 = st.columns(3)
    m1.metric("Latency", f"{trace.latency_ms:.0f} ms")
    m2.metric("Total Tokens", f"{trace.total_tokens:,}")
    m3.metric("Citations", len(resp.citations))

    col_a, col_b = st.columns(2)
    with col_a:
        with st.container(border=True):
            st.markdown("**Why It Was Rejected**")
            st.write(resp.explanation)
        with st.container(border=True):
            st.markdown("**Applicable Deadlines**")
            st.write(resp.deadline_guidance)

    with col_b:
        with st.container(border=True):
            st.markdown("**Suggested Next Step**")
            st.write(resp.suggested_next_step)
        st.info(f"**Beneficiary Protection:** {resp.beneficiary_protection_note}")

    st.markdown(f"**Grounded Policy Citations ({len(resp.citations)})**")
    if resp.citations:
        for i, cit in enumerate(resp.citations, start=1):
            badge = "🟢 current" if cit.status == "current" else "🟠 superseded"
            page_str = f"Page {cit.page_number}" if cit.page_number else "Page N/A"
            with st.container(border=True):
                st.markdown(f"**[{i}] {cit.source_title}**")
                st.caption(f"{page_str}  |  Clause: `{cit.clause_id}`  |  ID: `{cit.chunk_id}`  |  {badge}")
    else:
        st.caption("No policy citations were attached for this response.")

    with st.expander("Observability Trace"):
        st.json(trace.model_dump())


# --- Render Chat History ---
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            st.write(msg["content"])
        else:
            render_assistant_card(msg["response"], msg["trace"])

# --- Handle New Input or Follow-Up ---
user_input = st.chat_input("Ask about your claim rejection or a follow-up question...") or demo_prompt

if user_input:
    st.session_state.messages.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.write(user_input)

    # Contextualize follow-up using the most recent user turn so retrieval stays grounded
    prior_user_msgs = [m["content"] for m in st.session_state.messages[:-1] if m["role"] == "user"]
    if prior_user_msgs:
        contextual_query = f"Previous question: {prior_user_msgs[-1]} | Follow-up: {user_input}"
    else:
        contextual_query = user_input

    cq = ClaimQuery(
        query=contextual_query,
        user_role=user_role,
        rejection_code=rejection_code.strip() or None,
        hospital_type=hospital_type,
        days_since_rejection=int(days_elapsed),
    )

    with st.chat_message("assistant"):
        with st.spinner("Searching AB-PMJAY policy corpus..."):
            resp, trace = wf.run(cq)
        render_assistant_card(resp, trace)

    st.session_state.messages.append(
        {"role": "assistant", "response": resp, "trace": trace}
    )