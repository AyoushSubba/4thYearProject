## AB-PMJAY Claim Rejection & Grievance Assistant (Project 5)

## Project Overview
Capstone project for **AI for Ayushman Bharat (AB-PMJAY)**: answers *"Why was this claim rejected, what valid next step remains, and what deadlines apply?"* for beneficiaries and frontline assistors, while blocking hallucinated recourse and unverified deadlines.

## Implemented Architecture (Phases 1–3)
- **Acquisition (`src/acquisition/`)**: `scraper.py`, `change_detector.py`, `build_manifest.py` — discovers and version-tracks official Haryana + national NHA PDFs (`GrievanceRedressal.pdf`, `HBP.pdf`, `DocumentSOP.pdf`, `AntiFraudGuidelines.pdf`, `BeneficiaryIdentification.pdf`).
- **Processing (`src/processing/`)**: `pdf_processor.py` — extracts page-level chunks with `clause_id`, `code_tags`, and TOC dot-leader filtering into `data/processed/chunks.jsonl`.
- **Hybrid Retrieval (`src/database/`)**: `schema.sql`, `phase2_rules.sql`, `pg_retriever.py` (`PostgresHybridRetriever`) — PostgreSQL 18 + `pgvector` HNSW + `tsvector` GIN with SQL RRF (`k=60`), NHA guideline boosting, tender-doc downweighting, and page/text deduplication.
- **Deterministic Rules & Gate (`src/rules/`)**:
  - `deadline_calculator.py` — `deterministic_rules` lookup (`has_claim_context` guard) + Python calendar/working-day deadline math.
  - `validation_gate.py` — `apply_validation_gate()` strips ungrounded citations, enforces Python-computed deadlines, and blocks unsupported answers.
- **RAG Workflows (`src/rag/`)**:
  - `contracts.py` — Pydantic v2 schemas (`ClaimQuery`, `Citation`, `RejectionExplanation`, `TraceRecord`).
  - `llm_client.py` — `OpenAICompatibleLLM` (Groq/Gemini via `.env`, `MAX_CHUNK_CHARS=900`, `BadRequestError` JSON-mode fallback, `429`/`503` backoff) + `OfflineFallbackLLM`.
  - `workflow.py` — `Phase1RAGWorkflow` (plain hybrid RAG).
  - `workflow_phase2.py` — `Phase2RAGWorkflow` (`lookup_rules -> retrieve_evidence -> generate_explanation -> validate_gate`).
  - `workflow_phase3.py` — `Phase3RAGWorkflow` (bounded agentic RAG with `max_retries=1` corrective query rewrite).
- **Evaluation (`src/eval/`)**: `benchmark_phase1.py`, `benchmark_phase2.py`, `benchmark_phase1_vs_phase2.py`.
- **UI (`app/streamlit_app.py`)**: Multi-turn Streamlit app with Phase 1/2/3 switcher, LLM follow-up query rewriter, claim context sidebar, expandable citation excerpt cards, and observability trace.

## Environment & Critical Constraints
- **Virtualenv**: `source ../project/bin/activate` (Python 3.14, Ubuntu 26.04, no `sudo`, no `docker`).
- **Storage Paths**:
  - PostgreSQL data lives at `~/.pmjay_pgdata` (never inside `7th SEM/` because the space breaks `postgres`).
  - `fastembed` (`BAAI/bge-small-en-v1.5`, 384-dim) cache lives at `~/.fastembed_cache`.
- **Single-Writer DB Lock**: Stop Streamlit (`fuser -k 8505/tcp || true`) before running CLI scripts or benchmarks that initialize `PostgresHybridRetriever()`.
- **Secrets**: Never commit `.env` or API keys (`.env` must remain in `.gitignore`).

## Coding & Domain Rules
1. `ClaimQuery.user_role` only accepts `'beneficiary'` or `'assistor'`.
2. Never let the LLM invent rejection codes, appeal rights, or deadline math—deterministic rules and `apply_validation_gate()` are authoritative.
3. Preserve `Phase1RAGWorkflow`, `Phase2RAGWorkflow`, and `Phase3RAGWorkflow` as separate classes for side-by-side benchmarking.
4. Always provide Conventional Commits messages (`feat(...)`, `fix(...)`, `perf(...)`) for code changes.

## Common Commands
- **Run UI:** `fuser -k 8505/tcp || true && streamlit run app/streamlit_app.py --server.port 8505`
- **Refresh corpus:** `python3 -m src.acquisition.scraper && python3 -m src.acquisition.change_detector && python3 -m src.processing.pdf_processor && python3 -m src.database.pg_retriever`
- **Test Phase 3:** `python3 -m src.rag.workflow_phase3`
- **Compare Phase 1 vs 2:** `python3 -m src.eval.benchmark_phase1_vs_phase2`