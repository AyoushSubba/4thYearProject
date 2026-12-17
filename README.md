# AB-PMJAY Claim Rejection and Grievance Assistant

An evidence-grounded assistant that helps beneficiaries and hospitals understand **claim rejections** and **grievance redressal** under **Ayushman Bharat – Pradhan Mantri Jan Arogya Yojana (AB-PMJAY)**.

It retrieves relevant policy passages, applies verified deterministic rules, and generates a plain-language explanation with supporting references and possible next steps.

> **Core principle: AI explains, but rules decide.**

---

## Table of Contents

1. [Problem Statement](#1-problem-statement)
2. [Objectives](#2-objectives)
3. [System Architecture](#3-system-architecture)
4. [Development Phases](#4-development-phases)
5. [Technology Stack](#5-technology-stack)
6. [Project Structure](#6-project-structure)
7. [Setup and Usage](#7-setup-and-usage)
8. [Evaluation](#8-evaluation)
9. [Design Principles](#9-design-principles)
10. [Current Status](#10-current-status)
11. [Limitations](#11-limitations)
12. [Vision](#12-vision)

---

## 1. Problem Statement

Claim rejection and grievance handling under AB-PMJAY span many guidelines, procedures and policy documents. Understanding why a claim was rejected is difficult because:

- Relevant information is distributed across multiple official documents.
- Policy language is hard for beneficiaries and healthcare providers to follow.
- Missing documents and procedural requirements affect claim processing.
- Grievance procedures involve different authorities and escalation levels.

This project makes policy information easier to understand while keeping every answer grounded in documented rules and evidence.

## 2. Objectives

- Collect and process official AB-PMJAY policy documents.
- Maintain document versions and detect changes in source documents.
- Retrieve relevant policy passages using hybrid information retrieval.
- Apply deterministic rules for structured decisions (deadlines, authorities, recourse).
- Generate understandable explanations using a language model.
- Provide supporting policy references and possible grievance or corrective steps.
- Validate generated responses against retrieved evidence, and abstain when evidence is insufficient.

---

## 3. System Architecture

### 3.1 End-to-end flow

```mermaid
flowchart TD
    U["User query + structured intake<br/>(role, issue, hospital status, event dates, grievance status)"]
    U --> QP["Query processing"]

    QP --> HR
    QP --> RE

    subgraph EV["Evidence path"]
        HR["Hybrid retrieval<br/>semantic + full-text + phrase<br/>fused with RRF"]
        KB[("PostgreSQL + pgvector<br/>policy chunks")]
        KB --> HR
    end

    subgraph RU["Rule path"]
        RE["Deterministic rule engine<br/>rule matching + deadline calculation"]
        RT[("Verified rules table")]
        RT --> RE
    end

    HR --> GEN["LLM response generation<br/>explains retrieved evidence and rule results"]
    RE --> GEN

    GEN -->|"evidence missing or weak"| RW["Rewrite query<br/>(one bounded retry, LangGraph)"]
    RW --> HR

    GEN --> VG["Validation gate<br/>checks citations and rules, or abstains"]
    RE --> VG
    VG --> OUT["Explanation + evidence with page references + next steps"]
```

### 3.2 Text version of the diagram

```text
              User query + structured intake facts
                              |
                              v
                      Query processing
                              |
             +----------------+----------------+
             |                                 |
             v                                 v
   Hybrid retrieval                  Deterministic rule engine
   (PostgreSQL + pgvector)           (rules table + deadlines)
   semantic + full-text + phrase               |
   fused with RRF                              |
             |                                 |
             +----------------+----------------+
                              |
                              v
                 LLM explanation generation  <---+
                              |                  | one bounded retry:
                  evidence weak? ----------------+ rewrite query, retrieve again
                              |
                              v
                       Validation gate
                              |
                              v
        Explanation + evidence (document, page) + next steps
```

### 3.3 Document acquisition

Collects policy documents from official sources.

- Web-based PDF discovery, URL collection and deduplication.
- Document metadata and SHA-256 hashing.
- HTTP change detection using ETag and Last-Modified headers.
- Conditional requests to avoid unnecessary downloads.
- Preservation of previous document versions.
- Tracking of missing and reappearing documents.

### 3.4 PDF processing and chunking

- PDF text extraction (page level) using `pypdf`.
- Text cleaning and noise filtering.
- Chunking with overlap and clause identification.
- Metadata preserved: document title, URL, page number, effective date where available.
- Output stored as JSONL (`data/processed/chunks.jsonl`, about 6,000 chunks) for database ingestion.

### 3.5 Knowledge base

PostgreSQL with the **pgvector** extension. Each chunk stores its document identifier, source title and URL, page number, clause information, content, status, code tags, a 384-dimension embedding (`BAAI/bge-small-en-v1.5`) and a generated full-text search vector. The schema uses an HNSW index for vector search and a GIN index for code tags.

### 3.6 Three-channel hybrid retrieval

| Channel | Method | Strength |
|---|---|---|
| Semantic | pgvector similarity on embeddings | Finds related meaning even when wording differs |
| Full-text | PostgreSQL full-text search | Matches key query terms |
| Phrase | Adjacent word pairs searched with `phraseto_tsquery` | Matches specific policy terminology |

**Reciprocal Rank Fusion (RRF)** merges the three rankings into one list.

### 3.7 Deterministic rule engine

Structured policy conditions are evaluated independently of the language model. The rules table currently holds **14 rules** covering, for example:

- Claim document submission windows (including offline or poor-connectivity cases).
- Claim turnaround and pre-authorization deemed-approval conditions.
- Provider-side grievance and appeal windows.
- Beneficiary grievance timelines and escalation to district, state and national grievance committees.

Each rule records its authority, applicable role, deadline value and unit, anchor event, allowed recourse, escalation target and source document, page and verification status. **Deadlines are calculated only when the required event date is available and the rule is verified.**

### 3.8 Response generation

The language model receives retrieved passages and structured rule results, and produces: an explanation of the claim issue, applicable requirements, supporting references, possible corrective actions, and relevant grievance or escalation steps. It explains the evidence; it does not invent policy rules. LLM access uses an OpenAI-compatible client (Groq or Gemini endpoints are configurable).

### 3.9 Validation gate

Before a response is returned, the gate:

- Checks citation references against retrieved evidence and removes unsupported citations.
- Verifies rule-related information and blocks unsupported deadline or recourse guidance.
- Prevents unsupported conclusions and abstains when evidence is insufficient.

> A citation that exists does not prove that every generated sentence is semantically supported. Stronger factual-claim verification remains an evaluation objective.

### 3.10 Bounded agentic retrieval

A LangGraph workflow with nodes `lookup_rules` → `retrieve_evidence` → `generate_explanation` → (`rewrite_query` → `retrieve_evidence`, at most once) → `validate_gate`. The retry is bounded to one corrective reformulation to avoid uncontrolled loops.

---

## 4. Development Phases

| Phase | Workflow | What it adds |
|---|---|---|
| Phase 1 | Plain RAG | Hybrid retrieval and LLM explanation |
| Phase 2 | Deterministic rules + validation gate | Rule matching, deadline calculation, citation and rule validation |
| Phase 3 | Bounded agentic RAG | Structured fact intake, one corrective query retry, verified-rule grounding |

The Streamlit app lets you run and compare all three workflows.

**Phase 3 implemented components:** structured fact intake, deterministic rule matching, deadline calculation, hybrid policy retrieval, bounded agentic retrieval, LLM-based explanation, and validation gate.

---

## 5. Technology Stack

| Component | Technology |
|---|---|
| Language | Python |
| Database | PostgreSQL (embedded server via `embedded-postgres`) |
| Vector search | pgvector (HNSW index) |
| Keyword search | PostgreSQL full-text search |
| Embedding model | BAAI/bge-small-en-v1.5 via FastEmbed |
| Ranking | Reciprocal Rank Fusion |
| PDF processing | pypdf |
| Agentic workflow | LangGraph |
| LLM access | OpenAI-compatible client (Groq / Gemini) |
| Interface | Streamlit |
| Testing | pytest |

---

## 6. Project Structure

```text
intelligent-system/
├── main.py                     # Runs the document acquisition scraper
├── app/
│   └── streamlit_app.py        # Web interface (Phase 1 / 2 / 3)
├── src/
│   ├── acquisition/            # Scraper, manifest, change detection
│   ├── processing/             # PDF extraction and chunking
│   ├── database/               # Schema, rules SQL, hybrid retriever
│   ├── rules/                  # Deadline calculator, validation gate
│   ├── rag/                    # Workflows (phase 1/2/3), LLM client, contracts
│   ├── intake/                 # Terminal structured-fact intake
│   ├── eval/                   # Phase benchmarks and gold-case runner
│   ├── evaluation/             # Retrieval metrics and query experiments
│   └── utils/                  # Hashing utilities
├── data/
│   ├── raw/                    # Downloaded policy PDFs
│   ├── processed/              # chunks.jsonl
│   ├── metadata/               # Manifest, discovery and change audit
│   └── eval/                   # retrieval_gold.json, gold_cases.json
└── tests/                      # Unit tests
```

---

## 7. Setup and Usage

### 7.1 Install

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirement.txt
```

### 7.2 Configure the LLM

Create a `.env` file in the project root (**never commit this file or share your API key**):

```env
GROQ_API_KEY=your_key_here
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=openai/gpt-oss-120b
# For Gemini instead: set GEMINI_API_KEY and the Gemini OpenAI-compatible base URL and model
```

### 7.3 Build the knowledge base

```bash
python main.py                              # discover and download policy PDFs
python -m src.acquisition.build_manifest    # build the document manifest
python -m src.processing.pdf_processor      # extract text and create chunks.jsonl
python -m src.database.pg_retriever         # start the embedded PostgreSQL, ingest chunks (see file for options)
```

### 7.4 Run the application

```bash
streamlit run app/streamlit_app.py
```

### 7.5 Run tests and evaluation

```bash
pytest tests/
python -m src.evaluation.evaluate_retrieval
python -m src.evaluation.compare_individual_variants
python -m src.evaluation.compare_multi_query
python -m src.eval.run_gold_phases
```

---

## 8. Evaluation

The project includes a gold retrieval dataset, a rule-level gold dataset and benchmark scripts.

### 8.1 Retrieval metrics

- **Recall@5 / Recall@10:** whether judged relevant evidence appears in the top 5 or 10 results.
- **MRR:** how highly the first directly relevant passage is ranked.
- **NDCG@5:** ranking quality with graded relevance (direct evidence = 2, supporting = 1).

The retrieval gold set has **4 manually judged cases**: incomplete discharge summary rejection, grievance redressal after rejection, implant procedure documentation, and intraocular lens barcode information for cataract claims. It is a small diagnostic set, not an exhaustive judgment of the knowledge base.

### 8.2 Query reformulation experiments

Macro-average results over the four cases:

| Metric | Original query | Policy-oriented variant | Multi-query RRF |
|---|---:|---:|---:|
| Recall@5 | 0.7500 | 0.8333 | 0.6667 |
| Recall@10 | 0.7500 | 0.9167 | 0.9167 |
| MRR | 0.7500 | 0.8125 | 0.6562 |
| NDCG@5 | 0.7135 | 0.7495 | 0.6095 |

- The policy-oriented variant improved all four metrics, retrieving the direct implant documentation passage at rank 1 where the original query missed the top 10.
- Multi-query RRF improved Recall@10 but reduced Recall@5, MRR and NDCG@5: more result lists increase coverage but can push relevant passages down.

**Interpretation and limitation:** the reformulations were written manually with knowledge of the policy wording, so results are preliminary and not proof of general performance. The single-query hybrid retriever remains the baseline.

### 8.3 Rule-level gold cases and tests

`data/eval/gold_cases.json` contains **12 pilot gold cases** (draft, pending policy-source review) covering clean rejection codes, open and expired deadline windows, partial claim data, insufficient evidence, no valid recourse, a non-rejection control and matcher-adversarial queries. The test suite covers validation, rule matching, deadline calculation, rule grounding and gold-case metadata (30 tests passing at last run).

### 8.4 Further evaluation needed

- Larger, more diverse retrieval test set with independently prepared queries.
- Evidence coverage on multi-part questions.
- Citation correctness and factual-claim support (valid citations vs no citations).
- Rule correctness and abstention when evidence is insufficient.
- Queries written in ordinary beneficiary language, not only policy terminology.

---

## 9. Design Principles

- **Evidence before explanation:** responses are grounded in retrieved policy documents.
- **Rules before generated conclusions:** deterministic rules handle structured decisions.
- **Traceability:** evidence carries document and page references.
- **Controlled generation:** the model explains verified information and does not invent requirements.
- **Uncertainty awareness:** insufficient or conflicting evidence is acknowledged, not hidden.

## 10. Current Status

Implemented: document acquisition, PDF processing, knowledge base, hybrid retrieval, deterministic rules and deadlines, response validation, bounded retrieval retry, and a Streamlit interface.

In progress:

- Expanding the retrieval gold dataset beyond four cases.
- Studying policy-aware query reformulation and when a retry is warranted.
- Improving citation validation and factual-claim support.
- Testing rule correctness and end-to-end response reliability.
- Handling missing, outdated or conflicting policy evidence.

## 11. Limitations

- Retrieved evidence does not by itself establish that a rejection is legally or procedurally justified.
- Some requirements apply only to specific procedures or circumstances.
- Publication dates and effective dates are not necessarily the same.
- Scanned PDFs may need OCR.
- Similar passages across documents can affect ranking.
- Generated explanations still need careful evaluation.

## 12. Vision

A transparent, evidence-grounded assistant that helps users understand AB-PMJAY claim issues and navigate grievance procedures. It supports understanding of policy information and does not replace the authorities responsible for official claim decisions.