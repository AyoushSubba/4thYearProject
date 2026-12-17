# AB-PMJAY Claim Rejection and Grievance Assistant

An evidence-grounded intelligent assistant designed to help understand claim rejections and grievance redressal under **Ayushman Bharat – Pradhan Mantri Jan Arogya Yojana (AB-PMJAY)**.

The system retrieves relevant policy documents, identifies applicable rules, and generates explanations with supporting evidence and possible next steps.

> **Core Principle: AI explains, but rules decide.**

## 1. Problem Statement

Under AB-PMJAY, claim rejection and grievance redressal involve multiple guidelines, operational procedures, and policy documents.

Understanding why a claim was rejected can be difficult because:

- Relevant information is distributed across multiple official documents.
- Policy language can be difficult for beneficiaries and healthcare providers to understand.
- Missing documents and procedural requirements can affect claim processing.
- Grievance procedures involve different authorities and escalation mechanisms.

This project aims to make policy information easier to understand while keeping decisions grounded in documented rules and evidence.

## 2. Project Objectives

- Collect and process official AB-PMJAY policy documents.
- Maintain document versions and detect changes in source documents.
- Retrieve relevant policy passages using hybrid information retrieval.
- Apply deterministic rules for structured decisions.
- Generate understandable explanations using a language model.
- Provide supporting policy references and possible grievance or corrective steps.
- Validate generated responses against retrieved evidence.

## 3. System Architecture

The system follows an evidence-grounded retrieval and decision-making architecture.

```text
             User Query / Claim Context
                       |
                       v
             Query Processing
                       |
             +---------+---------+
             |                   |
             v                   v
       Policy Retrieval     Deterministic
       (PostgreSQL)          Rule Engine
             |                   |
             v                   |
      Hybrid Retrieval           |
             |                   |
             v                   |
      Relevant Policy            |
         Evidence                |
             |                   |
             +---------+---------+
                       |
                       v
               Response Generation
                       |
                       v
                Validation Gate
                       |
                       v
          Explanation + Evidence +
             Possible Next Steps
```

### 3.1 Document Acquisition

The acquisition component collects policy documents from official sources.

Implemented capabilities include:

- Web-based PDF discovery.
- Document URL collection and deduplication.
- Document metadata and SHA-256 hashing.
- HTTP change detection using ETag and Last-Modified headers.
- Conditional requests to avoid unnecessary downloads.
- Preservation of previous document versions.
- Tracking of missing and reappearing documents.

### 3.2 PDF Processing and Chunking

Collected PDF documents are processed to extract useful policy information.

The processing pipeline includes:

- PDF text extraction.
- Page-level content extraction.
- Text cleaning and noise filtering.
- Document chunking with overlap.
- Clause identification.
- Metadata preservation, including document title, URL, page number, and effective date where available.

The processed chunks are stored in JSONL format for database ingestion.

### 3.3 Knowledge Base

The system uses PostgreSQL with the pgvector extension.

The knowledge base stores:

- Document identifiers.
- Source titles and URLs.
- Page numbers.
- Clause information.
- Policy content.
- Document status.
- Code tags.
- Vector embeddings.
- Full-text search representations.

Vector embeddings are generated using:

`BAAI/bge-small-en-v1.5`

The database supports vector similarity search and PostgreSQL full-text search.

### 3.4 Three-Channel Hybrid Retrieval

The retrieval component combines three retrieval channels.

**1. Semantic Retrieval**

Uses vector similarity to identify passages that are conceptually related to the user's query, even when the wording differs.

**2. Full-Text Retrieval**

Uses PostgreSQL full-text search to identify passages containing relevant query terms.

**3. Phrase-Based Retrieval**

Generates adjacent meaningful word pairs from the query and searches for matching phrases using PostgreSQL's `phraseto_tsquery`.

This helps retrieve policy passages containing specific terminology and expressions.

**Reciprocal Rank Fusion (RRF)** combines the rankings from all three channels into a unified ranking.

The objective is to improve retrieval quality by combining semantic similarity, keyword matching, and phrase-level matching.

### 3.5 Deterministic Rule Engine

The rule engine handles structured policy conditions independently of language-model generation.

It is designed to evaluate applicable rules, including:

- Claim-related requirements.
- Responsible authorities and roles.
- Procedural conditions.
- Grievance redressal mechanisms.
- Escalation procedures.
- Applicable timelines and deadlines.

The rule engine provides a structured basis for decisions rather than allowing the language model to independently determine policy outcomes.

### 3.6 Response Generation

The language model uses retrieved policy evidence and structured rule results to generate understandable explanations.

Expected response components include:

- Explanation of the relevant claim issue.
- Applicable policy requirements.
- Supporting document references.
- Possible corrective actions.
- Relevant grievance or escalation procedures.

The language model is responsible for explaining the evidence, not inventing policy rules.

### 3.7 Validation Gate

A validation component checks generated responses before they are returned.

Its responsibilities include:

- Checking citation references against retrieved evidence.
- Filtering unsupported citations.
- Verifying rule-related information.
- Preventing unsupported conclusions.
- Abstaining when sufficient evidence is unavailable.

Citation existence alone does not establish that every generated statement is semantically supported. Stronger factual-claim verification remains an important evaluation objective.

### 3.8 Bounded Agentic Retrieval

The system also includes a bounded retrieval-retry workflow using LangGraph.

When the initial retrieval is insufficient, the workflow can attempt a corrective query and retrieve evidence again.

The retry process is bounded to avoid uncontrolled retrieval loops.
## 3.9 Phase 3: Bounded Agentic RAG Workflow

The system implements a bounded agentic RAG workflow that combines policy retrieval, deterministic rule matching, LLM-based explanation generation, and evidence validation.

   ## Implemented Components

- **Structured Fact Intake:** Collects the user's role, issue category, hospital empanelment status, incident timing, and grievance registration status.
- **Deterministic Rule Matching:** Matches policy rules using user role, query information, and structured intake facts.
- **Deadline Calculation:** Calculates deadlines only when the required event date/time is available and the corresponding rule is verified in the policy corpus.
- **Hybrid Policy Retrieval:** Uses PostgreSQL with pgvector-based semantic retrieval and keyword-based retrieval.
- **Bounded Agentic Retrieval:** Supports one corrective query reformulation and retrieval attempt when the initial evidence is missing or insufficiently relevant.
- **LLM-Based Explanation:** Generates explanations using the retrieved policy passages.
- **Validation Gate:** Validates citations and applies verified deterministic rules to prevent unsupported deadline and recourse guidance.

    ## Current Evaluation Status

- Python compilation successful for the updated Phase 3 workflow and deadline calculator.
- 30 existing tests passed across validation, rule matching, deadline calculation, rule grounding, and gold-case metadata.
- End-to-end terminal intake and Phase 3 execution completed successfully.
- Relevant policy retrieval and evidence-grounded response quality remain under evaluation.

    ### Design Principle

**AI explains, but rules decide.**

The LLM is responsible for explaining policy information, while verified deterministic rules govern applicable procedural guidance and deadline calculations.

## 4. Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python |
| Database | PostgreSQL |
| Vector Database Extension | pgvector |
| Embedding Model | BAAI/bge-small-en-v1.5 |
| Vector Search | pgvector |
| Keyword Search | PostgreSQL Full-Text Search |
| Ranking | Reciprocal Rank Fusion |
| PDF Processing | PyMuPDF |
| Embedding Generation | FastEmbed |
| Agentic Workflow | LangGraph |
| Interface | Streamlit |

## 5. Project Workflow

1. Discover official policy documents.
2. Download documents and maintain their metadata.
3. Detect document changes and preserve previous versions.
4. Extract text from PDFs.
5. Clean and divide content into overlapping chunks.
6. Generate embeddings and store chunks in PostgreSQL.
7. Process user queries through hybrid retrieval.
8. Retrieve relevant policy evidence.
9. Evaluate applicable deterministic rules.
10. Generate an explanation using the retrieved evidence and rule results.
11. Validate the response and return the explanation with supporting references.

## 6. Evaluation

The project includes a gold evaluation dataset and benchmark scripts for measuring retrieval relevance and ranking quality.

### 6.1 Retrieval Metrics

The current retrieval evaluation uses:

- **Recall@5 and Recall@10:** Whether judged relevant evidence appears within the top five or ten retrieved passages.
- **Mean Reciprocal Rank (MRR):** How highly the first directly relevant passage is ranked.
- **Normalized Discounted Cumulative Gain (NDCG@5):** Ranking quality while accounting for graded relevance.

The gold dataset currently contains four initial test cases covering:

- Claim rejection due to an incomplete discharge summary.
- Grievance redressal after claim rejection.
- Hospital documentation for implant procedures.
- Intraocular lens barcode information for cataract surgery claims.

Relevance judgments distinguish direct evidence (grade 2) from supporting evidence (grade 1). The current dataset is a small diagnostic set and is not an exhaustive representation of all relevant passages in the knowledge base.

### 6.2 Query Reformulation Experiments

Experiments compared the original user query with two manually written alternatives for each test case.

The third query variant used more policy-oriented terminology and produced the following macro-average results:

| Metric | Original Query | Policy-Oriented Variant |
|---|---:|---:|
| Recall@5 | 0.7500 | 0.8333 |
| Recall@10 | 0.7500 | 0.9167 |
| MRR | 0.7500 | 0.8125 |
| NDCG@5 | 0.7135 | 0.7495 |

The policy-oriented variant improved all four metrics on this initial four-case benchmark. In particular, it retrieved the direct implant documentation passage at rank 1 for a case where the original query did not retrieve that passage in the top 10.

A separate multi-query RRF experiment combined the original query and both alternatives. Its macro-average results were:

| Metric | Original Query | Multi-Query RRF |
|---|---:|---:|
| Recall@5 | 0.7500 | 0.6667 |
| Recall@10 | 0.7500 | 0.9167 |
| MRR | 0.7500 | 0.6562 |
| NDCG@5 | 0.7135 | 0.6095 |

Although multi-query RRF improved Recall@10, it reduced Recall@5, MRR, and NDCG@5. This indicates that adding more query result lists can increase evidence coverage while also pushing relevant passages lower in the ranking.

**Interpretation and limitation:** These reformulations were manually authored with knowledge of the policy wording and relevant passages. The results are preliminary and should not be treated as proof of general performance. A larger benchmark with independently prepared queries and relevance judgments is needed before drawing broader conclusions. The experiments are diagnostic; policy-aware reformulation and adaptive query selection are not yet established as generally effective components of the production retrieval pipeline.

### 6.3 Further Evaluation Requirements

Further evaluation should measure:

- Retrieval relevance and ranking quality on a larger, more diverse test set.
- Evidence coverage across multi-part questions.
- Citation correctness and factual-claim support.
- Rule correctness.
- Response grounding.
- Abstention when evidence is insufficient.
- Performance on queries written in ordinary beneficiary language, not only policy terminology.

An important evaluation requirement is distinguishing between a response that contains valid citations and one that contains no citations at all.

## 7. Important Design Principles

**Evidence before explanation**

Responses should be grounded in retrieved policy documents.

**Rules before generated conclusions**

Deterministic rules handle structured policy decisions.

**Traceability**

Supporting evidence should include document and page references.

**Controlled generation**

The language model should explain verified information rather than independently inventing policy requirements.

**Uncertainty awareness**

The system should acknowledge insufficient or conflicting evidence instead of presenting unsupported conclusions.

## 8. Current Development Status

The project has implemented the major components of document acquisition, PDF processing, knowledge-base construction, hybrid retrieval, deterministic rules, response validation, and bounded retrieval retry.

Current development and evaluation focus on:

- Expanding the retrieval gold dataset beyond the initial four diagnostic cases.
- Investigating policy-aware query reformulation and when a retrieval retry is warranted.
- Improving evidence coverage without degrading top-ranked evidence.
- Improving citation validation and factual-claim support.
- Testing deterministic rule correctness.
- Evaluating end-to-end response reliability.
- Handling missing, outdated, or conflicting policy evidence.

The current experiments show that a manually written policy-oriented query can improve retrieval on some cases, while unconditional multi-query RRF can harm ranking quality. The existing single-query hybrid retriever remains the baseline; these findings have not yet justified replacing it with unconditional multi-query retrieval.

## 9. Limitations

- Retrieved evidence does not automatically establish that a claim rejection is legally or procedurally justified.
- Some policy requirements apply only to specific procedures or circumstances.
- Document publication dates and effective dates are not necessarily the same.
- Scanned PDFs may require additional OCR processing.
- Similar policy passages across multiple documents can affect retrieval ranking.
- Generated explanations require evidence validation and careful evaluation.

## 10. Project Vision

The objective is to build a transparent, evidence-grounded assistant that helps users understand AB-PMJAY claim-related issues and navigate grievance redressal procedures.

The system is intended to support understanding and access to policy information, not replace the authorities responsible for official claim decisions.