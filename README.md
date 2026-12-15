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

## Evaluation & Testing (`tests/`, `data/eval/`, `src/eval/`)

### Test & Benchmark Files
- **`data/eval/gold_cases.json`**: 12-case Gold Benchmark derived from `deterministic_rules` and cited policy clauses across `clean_code`, `deadline_window_open`, `deadline_window_expired`, `partial_claim_data`, `insufficient_evidence`, `no_valid_recourse`, `non_rejection_control`, and `matcher_adversarial`.
- **`src/eval/baseline_lookup.py`**: Simple domain baseline (pure code-to-recourse table lookup, no RAG/LLM).
- **`src/eval/run_gold_phases.py`**: Runs `gold_cases.json` across `Phase1RAGWorkflow`, `Phase2RAGWorkflow`, and `Phase3RAGWorkflow`.
- **`tests/`**: 49 offline `pytest` unit tests (`test_deadline_calculator.py`, `test_rule_matching.py`, `test_validation_gate.py`, `test_gold_cases.py`) using an in-memory SQLite shim in `conftest.py`.

### Commands
- **Offline unit tests:** `python3 -m pytest -v`
- **Code-lookup baseline:** `python3 -m src.eval.baseline_lookup`
- **3-Phase Gold Benchmark:** `fuser -k 8505/tcp || true && python3 -m src.eval.run_gold_phases`

### Key Evaluation Results (`gold_cases.json`)
- **Code-Lookup Baseline:** `mean_rule_recall = 0.50`, `deadline_correct_rate = 0.333`, `forbidden_rule_rate = 0.0`
- **Phase 1 (Plain Hybrid RAG):** `status_accuracy = 0.667 (8/12)`, `citation_validity_rate = 1.0`
- **Phase 2 (Deterministic Rules + Gate):** `status_accuracy = 0.917 (11/12)`, `citation_validity_rate = 1.0`
- **Phase 3 (Bounded Agentic Retry):** Fixes zero-citation rule misses (`G02`) via 1 bounded corrective retrieval pass while preserving abstention on out-of-scope exclusions (`G08`, `G09`).
