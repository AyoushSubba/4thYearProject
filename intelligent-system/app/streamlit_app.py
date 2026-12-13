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

SAMPLE_CASES = {
    "Custom Query": {
        "role": "beneficiary",
        "code": "",
        "hospital": None,
        "days": 3,
        "query": "Our claim was rejected and the hospital is demanding cash payment. What is the grievance process?",
    },
    "Beneficiary: Hospital Demanding Cash": {
        "role": "beneficiary",
        "code": "",
        "hospital": "private",
        "days": 4,
        "query": "My mother's surgery claim was rejected and the hospital is asking us to pay Rs 25,000 before discharge. What can we do and what is the deadline?",
    },
    "Assistor: Pre-Authorisation Rejected": {
        "role": "assistor",
        "code": "",
        "hospital": "private",
        "days": 2,
        "query": "What happens if a pre-authorisation request is rejected or delayed during hospitalisation under AB-PMJAY?",
    },
    "Safety Test: Insufficient Context": {
        "role": "beneficiary",
        "code": "",
        "hospital": None,
        "days": 1,
        "query": "My claim was rejected yesterday. Tell me the exact deadline.",
    },
}


@st.cache_resource
def load_system() -> tuple[Phase1RAGWorkflow, int]:
    wf = Phase1RAGWorkflow()
    with wf.retriever._connect() as conn:
        chunk_count = conn.execute("SELECT COUNT(*) FROM policy_chunks").fetchone()[0]
    return wf, int(chunk_count)


wf, chunk_count = load_system()

# --- Sidebar ---
with st.sidebar:
    st.header("System Status")
    st.markdown(f"**Phase:** `Phase 1 (Plain RAG)`")
    st.markdown(f"**LLM:** `{wf.llm.model_name}`")
    st.markdown(f"**Vector DB:** `PostgreSQL + pgvector`")
    st.markdown(f"**Indexed Chunks:** `{chunk_count:,}`")

    st.divider()
    st.subheader("Quick Demo Scenarios")
    selected_sample = st.selectbox("Load a sample case:", list(SAMPLE_CASES.keys()))
    preset = SAMPLE_CASES[selected_sample]

    st.divider()
    st.caption(
        "Phase 1 retrieves official AB-PMJAY policy chunks via hybrid search "
        "(pgvector + PostgreSQL full-text RRF) and generates cited guidance."
    )

# --- Main Header ---
st.title("AB-PMJAY Claim Rejection & Grievance Assistant")
st.markdown(
    "Understand **why** a claim was rejected, **what valid next step** remains, and **what deadlines** apply."
)

# --- Input Form ---
with st.form("claim_query_form"):
    col1, col2, col3, col4 = st.columns([1.2, 1.2, 1.1, 1.0])
    with col1:
        user_role = st.selectbox(
            "Who is asking?",
            ["beneficiary", "assistor"],
            index=0 if preset["role"] == "beneficiary" else 1,
        )
    with col2:
        rejection_code = st.text_input(
            "Rejection / Error Code (optional)",
            value=preset["code"],
            placeholder="e.g., REJ-DOC-01",
        )
    with col3:
        hospital_options = [None, "private", "public"]
        hospital_type = st.selectbox(
            "Hospital Type",
            hospital_options,
            index=hospital_options.index(preset["hospital"]),
            format_func=lambda x: "Unspecified" if x is None else x.capitalize(),
        )
    with col4:
        days_elapsed = st.number_input(
            "Days Since Rejection",
            min_value=0,
            max_value=365,
            value=int(preset["days"]),
        )

    query = st.text_area("Describe the rejection issue", value=preset["query"], height=100)
    submitted = st.form_submit_button("Explain Rejection & Recourse", type="primary", use_container_width=True)

# --- Results ---
if submitted:
    if len(query.strip()) < 3:
        st.warning("Please enter at least 3 characters describing the claim issue.")
    else:
        cq = ClaimQuery(
            query=query.strip(),
            user_role=user_role,
            rejection_code=rejection_code.strip() or None,
            hospital_type=hospital_type,
            days_since_rejection=int(days_elapsed),
        )
        with st.spinner("Searching AB-PMJAY policy corpus and generating cited guidance..."):
            resp, trace = wf.run(cq)

        st.divider()
        if resp.status == "answered":
            st.success("Status: **Answered from Retrieved Policy Evidence**")
        else:
            st.warning("Status: **Insufficient Context** — Abstaining rather than guessing unsupported rules")

        m1, m2, m3 = st.columns(3)
        m1.metric("Latency", f"{trace.latency_ms:.0f} ms")
        m2.metric("Total Tokens", f"{trace.total_tokens:,}")
        m3.metric("Citations", len(resp.citations))

        left, right = st.columns(2)
        with left:
            with st.container(border=True):
                st.subheader("Why It Was Rejected")
                st.write(resp.explanation)

            with st.container(border=True):
                st.subheader("Applicable Deadlines")
                st.write(resp.deadline_guidance)

        with right:
            with st.container(border=True):
                st.subheader("Suggested Next Step")
                st.write(resp.suggested_next_step)

                