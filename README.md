# AB-PMJAY Claim Rejection and Grievance Assistant

An AI-assisted system that helps beneficiaries and providers understand
claim rejection issues, locate relevant AB-PMJAY policy evidence, and
identify appropriate grievance or recourse steps.

> **Core principle: The AI explains, but rules decide.**

The system combines policy-document retrieval, deterministic rule
checks, and an LLM-generated explanation. The LLM is not the authority
for deadlines, eligibility, or appeal rights; those must be grounded in
the project's rule data and supporting policy evidence.

## Project objectives

-   Explain claim rejection issues in clear language.
-   Retrieve relevant policy passages from official scheme documents.
-   Distinguish beneficiary grievance routes from provider-specific
    recourse.
-   Apply deterministic rules and deadline calculations where the source
    material supports them.
-   Return explanations with supporting evidence and citations.
-   Avoid presenting uncertain or unsupported policy interpretations as
    confirmed facts.

## User roles

The system currently models two roles:

-   **Beneficiary** --- a patient or scheme beneficiary seeking an
    explanation or help with a grievance.
-   **Provider** --- a hospital or other authorized provider seeking
    information about provider-side claim processes.

The role must represent whose rights or process are being evaluated. A
beneficiary asking about a hospital's rejected claim must not
automatically be given provider-only appeal rights.

## High-level architecture

``` text
User question
    |
    v
Identify role and claim context
    |
    +------------------------------+
    |                              |
    v                              v
Deterministic rule lookup      Policy evidence retrieval
    |                              |
    |                         +----+----+
    |                         |         |
    |                         v         v
    |                    Semantic    Keyword
    |                    retrieval   retrieval
    |                         |         |
    |                         +----+----+
    |                              |
    |                         Rank fusion
    |                              |
    +--------------+---------------+
                   |
                   v
          LLM explanation
                   |
                   v
       Validation against rules
          and retrieved evidence
                   |
          +--------+--------+
          |                 |
          v                 v
     Supported answer   Abstain / qualify
```

## Main components

### 1. Policy acquisition and processing

The acquisition pipeline collects policy and guideline documents from
configured sources. Documents are processed into text and divided into
retrievable chunks. Source metadata such as document title, URL, page
number, clause, effective date, and status should be retained so that
retrieved passages can be traced back to their origin.

Always verify that a source is official, current, and applicable before
treating it as authoritative. A newly discovered or downloaded document
is not automatically an approved policy source.

### 2. Hybrid retrieval

The retrieval layer uses:

-   **FastEmbed** to generate text embeddings.
-   **PostgreSQL with pgvector** to store and search embedding vectors.
-   **PostgreSQL full-text search** (`tsvector`) for keyword-based
    retrieval.
-   **Reciprocal Rank Fusion (RRF)** to combine semantic and keyword
    rankings.

The retriever is implemented in `src/database/pg_retriever.py`.

The configured embedding model is:

``` text
BAAI/bge-small-en-v1.5
```

This model produces 384-dimensional embeddings. The same model and
compatible preprocessing must be used for both document chunks and user
queries.

**Important:** If the embedding model is changed, re-embed every stored
chunk before using semantic search. Two models can both produce
384-dimensional vectors while their vectors remain incompatible. Do not
mix embeddings from different models in the same retrieval index.

### 3. Deterministic rules

Rules are used for policy decisions that should not be left to free-form
LLM generation, such as role applicability and supported deadline
calculations.

Rules should be traceable to their source document and page or clause.
Rules marked for review or affected by conflicting source material must
be treated as uncertain rather than presented as settled policy.

### 4. Explanation generation

The LLM uses the retrieved evidence and applicable rule results to
explain the issue in accessible language. It should not invent rejection
codes, policy requirements, appeal rights, deadlines, or citations.

### 5. Validation

The validation layer checks the generated response against the available
rule results and retrieved evidence. Unsupported claims should be
removed, qualified, or blocked rather than presented as facts.

## Technology stack

-   Python
-   FastEmbed
-   `BAAI/bge-small-en-v1.5` embedding model
-   PostgreSQL
-   pgvector
-   PostgreSQL full-text search
-   Psycopg
-   LangGraph
-   OpenAI-compatible LLM integration
-   Streamlit
-   Pytest

See `requirement.txt` for the project's Python dependencies.

## Repository layout

The main project areas include:

``` text
.
├── app/                  # Application interface and application components
├── src/                  # Core source code
│   └── database/         # PostgreSQL, pgvector, and hybrid retrieval
├── tests/                # Automated tests
├── tools/                # Supporting tools
├── data/                 # Processed project data (if present locally)
├── main.py               # Project entry point
├── requirement.txt       # Python dependencies
└── README.md             # Project documentation
```

The exact contents may evolve as the project develops.

## Setup

### 1. Clone or open the repository

Open a terminal in the project root directory.

### 2. Create and activate a virtual environment

For Linux:

``` bash
python3 -m venv .venv
source .venv/bin/activate
```

If you already use a project virtual environment, activate that
environment instead of creating another one.

### 3. Install dependencies

``` bash
python -m pip install --upgrade pip
python -m pip install -r requirement.txt
```

Check the installed dependency consistency:

``` bash
python -m pip check
```

Resolve any reported dependency conflicts before running the
application. Avoid installing unrelated embedding libraries unless the
project code or dependency list requires them.

### 4. Configure environment variables

Create or update a local `.env` file using the variables required by the
application and its LLM integration.

-   Keep API keys and credentials private.
-   Do not commit `.env` to Git.
-   Do not overwrite an existing `.env` when updating project files.
-   If `DATABASE_URL` is configured, the retriever uses that database
    connection.
-   If no database URL is supplied, the current retriever code attempts
    to use its embedded PostgreSQL configuration.

Use the variable names expected by the current application code; do not
assume that an example variable name is supported until it is verified
in the source.

## Database and embedding setup

The retriever defines these project paths:

-   Schema: `src/database/schema.sql`
-   Processed chunks: `data/processed/chunks.jsonl`
-   FastEmbed cache: `~/.fastembed_cache`
-   Embedded PostgreSQL data directory: `~/.pmjay_pgdata`

The retriever provides methods to initialize the schema and ingest
processed chunks. The module also contains a direct execution example:

``` bash
python -m src.database.pg_retriever
```

Run this only after checking the database configuration and confirming
that the processed chunks file exists. The module's direct execution
path initializes the schema and ingests chunks; it is not merely a
read-only test.

When using `BAAI/bge-small-en-v1.5` for the first time, FastEmbed may
need to download the model. Ensure that the machine can access the model
repository, or that the model is already available in the local cache.
The code first attempts local-only loading and then retries without that
restriction if loading fails.

If you previously ingested vectors using
`sentence-transformers/all-MiniLM-L6-v2`, regenerate the embeddings for
all chunks using `BAAI/bge-small-en-v1.5` before relying on semantic
retrieval. Back up any important database data before re-ingestion or
database changes.

## Running the application

The repository's application entry point and launch command should be
confirmed against the current `main.py` and `app/` files.

For example, if `main.py` is the Streamlit application entry point,
launch it with:

``` bash
python -m streamlit run main.py
```

If the application is launched through a different module or script, use
that project's configured entry point instead.

## Tests

Run the automated tests from the project root:

``` bash
python -m pytest
```

A passing test suite helps verify code behavior, but it does not by
itself prove that policy interpretations are legally or operationally
correct. Policy rules and source documents require separate review.

## Important policy and safety considerations

-   Pre-authorisation rejection and post-treatment claim rejection are
    different events.
-   Provider-side appeal rights must not be presented as beneficiary
    rights.
-   Beneficiary grievance procedures and provider recourse procedures
    must remain distinct.
-   A deadline must be calculated from the correct source-defined anchor
    event. Do not assume every deadline starts on the rejection date.
-   Treat conflicting, outdated, incomplete, or review-pending source
    material cautiously.
-   Every material policy explanation should be supported by traceable
    evidence.
-   If the evidence or rule set is insufficient, the system should
    clearly communicate uncertainty or abstain.

## Git hygiene

Before committing changes:

``` bash
git status
```

Review the files being staged. Do not commit:

-   `.env` files or API keys
-   Virtual environments such as `.venv/` or `project/`
-   Local database files or database data directories
-   Model caches
-   Temporary logs or generated files that are not intended to be
    version-controlled

Stage only the intended source, test, configuration, and documentation
files.

## Project status

This README describes the intended integrated architecture and the
configuration visible in the project context. Confirm launch commands,
environment-variable names, current rule-table contents, and database
behavior against the checked-out source before treating this document as
an exhaustive deployment guide.
