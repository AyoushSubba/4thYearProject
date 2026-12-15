# AB-PMJAY Claim Rejection & Grievance Assistant (Project 5)

## Project Overview
Capstone project for **AI for Ayushman Bharat (AB-PMJAY)**: answers *"Why was this claim rejected, what valid next step remains, and what deadlines apply?"* for beneficiaries and frontline assistors, while blocking hallucinated recourse and unverified deadlines.

## Implemented Architecture (Phases 1–3)
- **Acquisition (`src/acquisition/`)**: `scraper.py`, `change_detector.py`, `build_manifest.py` — discovers and version-tracks official Haryana + national NHA PDFs (`GrievanceRedressal.pdf`, `HBP.pdf`, `DocumentSOP.pdf`, `AntiFraudGuidelines.pdf`, `BeneficiaryIdentification.pdf`).
- **Processing (`src/processing/`)**: `pdf_processor.py` — extracts page-level chunks with `clause_id`, `code_tags`, and TOC dot-leader filtering into `data/processed/chunks.jsonl`.
- **Hybrid Retrieval (`src/database/`)**: `schema.sql`, `phase2_rules.sql`, `pg_retriever.py` (`PostgresHybridRetriever`) — PostgreSQL 18 + `pgvector` HNSW + `tsvector` GIN with SQL RRF (`k=60`), NHA guideline boosting, tender-doc downweighting, and page/text deduplication.
- **Deterministic Rules & Gate (`src/rules/`)**:
  - `deadline_calculator.py` — `deterministic_rules` lookup (`has_claim_context` guard) + Python calendar/working-day deadline math.
  - `validation_gate.py` — `apply_validation_gate()` strips ungrounded citations, enforces Python-computed deadlines and rule-derived recourse, and blocks unsupported answers.
- **RAG Workflows (`src/rag/`)**:
  - `contracts.py` — Pydantic v2 schemas (`ClaimQuery`, `Citation`, `RejectionExplanation`, `TraceRecord`).
  - `llm_client.py` — `OpenAICompatibleLLM` (Groq/Gemini via `.env`, `MAX_CHUNK_CHARS=900`, `BadRequestError` JSON-mode fallback, `429`/`503` backoff) + `OfflineFallbackLLM`.
  - `workflow.py` — `Phase1RAGWorkflow` (plain hybrid RAG, LangGraph).
  - `workflow_phase2.py` — `Phase2RAGWorkflow` (LangGraph; `lookup_rules -> retrieve_evidence -> generate_explanation -> validate_gate`).
  - `workflow_phase3.py` — `Phase3RAGWorkflow` (LangGraph, bounded agentic RAG with `max_retries=1` corrective query rewrite).
- **Evaluation (`src/eval/`)**: see [Evaluation & Testing](#evaluation--testing).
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

---

## Evaluation & Testing

### Files
| Path | Purpose |
|---|---|
| `data/eval/gold_cases.json` | 12-case **draft** gold benchmark (`G01`–`G12`). Cases are derived from the `deterministic_rules` table (`phase2_rules.sql`), not from manual review of the PDFs. Each case lists required rules, allowed rules, forbidden rules, expected deadlines, and expected status. |
| `src/eval/rules_loader.py` | Loads `src/database/phase2_rules.sql` into in-memory SQLite, so tests and the baseline use the exact same rule rows as PostgreSQL with no server and no DB lock. |
| `src/eval/baseline_lookup.py` | Side baseline: pure rejection-code → recourse table lookup (no retrieval, no LLM). Abstains when no code is supplied. |
| `src/eval/run_gold_phases.py` | Runs the gold cases through `Phase1RAGWorkflow`, `Phase2RAGWorkflow`, and `Phase3RAGWorkflow` and prints a JSON summary. |
| `tests/` | 49 offline `pytest` tests (`test_deadline_calculator.py`, `test_rule_matching.py`, `test_validation_gate.py`, `test_gold_cases.py`). `conftest.py` routes `fetch_matching_rules()` to the SQLite copy of the rules. |

### Gold benchmark strata
| Stratum | Cases |
|---|---|
| `clean_code` | G01, G02 |
| `deadline_window_open` | G03 |
| `deadline_window_expired` | G04, G05 |
| `partial_claim_data` | G06, G07 |
| `insufficient_evidence` | G08, G12 |
| `no_valid_recourse` | G09 |
| `non_rejection_control` | G10 |
| `matcher_adversarial` | G11 |

**Not yet covered:** `ambiguous_code` and `procedure_version`. The rules table has no code→cause relation and no procedure supersession data, so gold for these cannot be written without inventing rejection codes.

### Commands
```bash
# Offline unit tests (no DB, no LLM)
python3 -m pytest -v

# Code-lookup baseline (no DB needed)
python3 -m src.eval.baseline_lookup

# 3-phase gold benchmark (needs Postgres + LLM key; stop Streamlit first)
fuser -k 8505/tcp || true
python3 -m src.eval.run_gold_phases 2>&1 | tee gold_run.txt
```

### Unit test results
**49 passed** (0.11 s). The suite includes regression tests for six defects found while writing it. Each was found by the test suite, fixed, and is now covered by a regression test:

| Defect | Where |
|---|---|
| `"charge"` keyword matched inside `"discharge"`, wrongly offering the out-of-pocket complaint route | rule matcher |
| `"appeal"` keyword applied the 30-day DGNO/GRC appeal window to ordinary claim rejections | rule matcher |
| Rule protection note never applied (the default `"Not specified…"` string is truthy) | validation gate |
| Model-invented recourse survived the gate when one citation was valid | validation gate |
| Model-written deadline passed through unchecked when no rule matched | validation gate |
| `phase` literal only allowed `phase_1_plain_rag`, so gated responses failed schema round-trip | `contracts.py` |

### Gold benchmark results (12 cases, two runs on two models)

The benchmark was run twice, with all three phases on the **same model within each run**. Run A used `openai/gpt-oss-20b` (confirm against your `.env`). Run B used `<FILL IN: the LLM_MODEL value you ran with>`.

**Run A: `openai/gpt-oss-20b`**

| Metric | Phase 1 (plain RAG) | Phase 2 (rules + gate) | Phase 3 (bounded agentic) |
|---|---|---|---|
| Status accuracy | 0.583 (7/12) | 0.917 (11/12) | 0.917 (11/12) |
| Citation validity | 1.000 | 1.000 | 1.000 |
| Abstention precision¹ | 0.286 (2/7) | 0.667 (2/3) | 1.000 (1/1) |
| Abstention recall¹ | 1.000 (2/2) | 1.000 (2/2) | 0.500 (1/2) |
| Avg latency (ms)² | 9,403 | 13,141 | 14,344 |
| Avg total tokens | 1,904 | 1,935 | 2,245 |
| Failed cases | G01, G02, G05, G06, G07 | G02 | G08 |

**Run B: `<FILL IN MODEL NAME>`**

| Metric | Phase 1 (plain RAG) | Phase 2 (rules + gate) | Phase 3 (bounded agentic) |
|---|---|---|---|
| Status accuracy | 0.917 (11/12) | **1.000 (12/12)** | 0.917 (11/12) |
| Citation validity | 1.000 | 1.000 | 1.000 |
| Abstention precision¹ | 0.667 (2/3) | 1.000 (2/2) | 1.000 (1/1) |
| Abstention recall¹ | 1.000 (2/2) | 1.000 (2/2) | 0.500 (1/2) |
| Avg latency (ms)² | 10,595 | 15,956 | 15,800 |
| Avg total tokens | 2,043 | 2,119 | 2,127 |
| Failed cases | G11 | none | G08 |

**Code-lookup baseline** (model-independent): `mean_rule_recall = 0.500`, `deadline_correct_rate = 0.333`, `forbidden_rule_rate = 0.000`. It abstains whenever no rejection code is supplied.

¹ Derived by hand from the per-case output; gold expects abstention (`insufficient_context`) only on G08 and G09.
² Per-case latency ranges from about 1.3 s to 22.6 s within the same phase, consistent with provider rate limiting and backoff, so treat latency as indicative only.

### What the results show
- **Phase 2 is the most reliable phase.** It scored 0.917 and 1.000, never worse than any other phase in either run, and it is the only phase with 100% abstention precision and recall in Run B.
- **Phase 1's accuracy depends heavily on the model.** It scored 0.583 in Run A and 0.917 in Run B. In Run A it over-abstained on five cases where the rules table supports an answer (G01, G02, G05, G06, G07). In Run B that disappeared and its only miss was G11. The Phase 2 advantage over Phase 1 was +0.334 in Run A but only +0.083 in Run B (one case). With two runs this is consistent with the rules layer making the system less sensitive to the model, but it is not proof.
- **Phase 3 never beat Phase 2 on status accuracy.** In Run A it fixed G02 (which Phase 2 missed) but in both runs it **fails G08**, answering with citations where gold expects abstention. G08 is the claim-appeal vs. grievance-appeal case, so this is the failure mode the project exists to prevent. Because it repeats across two different models, it looks systematic. A likely cause is that the corrective retrieval pass adds loosely related evidence that the model then treats as support, but this has not been verified; inspect the G08 trace to confirm.
- **Phase 3's extra cost varies.** Its token overhead over Phase 2 was +16% in Run A and +0.4% in Run B.
- **Phase 1 failed G11** in Run B (the "discharge" adversarial case) by abstaining with one citation, even though the rules support an answer.
- **No-valid-recourse (G09) was handled correctly by every phase in both runs.**
- **Citation validity is 1.0 everywhere,** but this check only confirms that a cited chunk was in the retrieved set. It does not show that the chunk supports the claim.
- **Sample size.** With 12 cases, one case is 8.3 points, and a single run per model per phase gives no variance estimate. Treat all differences as indicative, not statistically conclusive.

### Known limitations and open work
1. **Gold set is a draft.** It has not been expert-adjudicated, covers only recourse that exists in the 4-rule table, and omits `ambiguous_code` and `procedure_version`.
2. **Runner reports status accuracy and citation validity only.** Deadline correctness, recourse validity, abstention metrics, and per-case end-to-end forbidden-rule checks are not yet computed by `run_gold_phases.py`. The abstention figures above were derived by hand from its output.
3. **Deadline anchor.** Every deadline counts from `days_since_rejection`, but the rules start their clocks at discharge, grievance registration, or grievance resolution. The rules table needs an `anchor_event` column and `ClaimQuery` needs matching fields.
4. **Unknown elapsed time.** The workflows default a missing `days_since_rejection` to `0`. Cases G06 and G07 can therefore show a "days remaining" figure that cannot actually be computed. This is not yet covered by a test.
5. **Small rules table.** Only four rules (`RULE-GRV-DGNO-15D`, `RULE-GRV-APPEAL-30D`, `RULE-CLAIM-DOC-7D`, `RULE-OOP-CASH-15D`) and a single rejection-code key (`REJ DOC`). Document in the report whether this code is an official NHA code or project-defined.
6. **Working-day arithmetic** skips Sundays and listed holidays only, and no rule currently uses `day_type = 'working'`. The definition should be confirmed against the SOP before relying on it.
7. **Tests run on SQLite, not PostgreSQL.** `phase2_rules.sql` uses syntax both accept, but any future PostgreSQL-only syntax would break the shim.
8. **Two runs, one per model.** Results moved noticeably between runs (Phase 1: 0.583 → 0.917), so conclusions are model-dependent. Repeat runs per model before claiming a ranking. Within a run all three phases must use the same model.
9. **API quota.** Groq's free tier currently allows about 100 requests per model per day. One full 3-phase run uses roughly 36 requests plus retries, so reruns may need a different model or provider. Model is set by `LLM_MODEL` in `.env` (`load_dotenv(override=True)`, so the file wins over shell variables).
10. **Not implemented:** Langfuse/RAGAS integration, FastAPI + Docker packaging, SLM fine-tuning track, and Phase 4 (governed real-data grounding).