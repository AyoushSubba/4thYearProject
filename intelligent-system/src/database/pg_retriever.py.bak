from __future__ import annotations

import atexit
import json
import os
from pathlib import Path
from typing import Any

import embedded_postgres
import psycopg
from fastembed import TextEmbedding
from pgvector.psycopg import register_vector

EMBED_CACHE_DIR = Path.home() / ".fastembed_cache"
SCHEMA_FILE = Path("src/database/schema.sql")
CHUNKS_FILE = Path("data/processed/chunks.jsonl")
PGDATA_DIR = Path.home() / ".pmjay_pgdata"
MODEL_NAME = "BAAI/bge-small-en-v1.5"


class PostgresHybridRetriever:
    def __init__(self, dsn: str | None = None, model_name: str = MODEL_NAME) -> None:
        self._pg_server = None
        env_dsn = dsn or os.getenv("DATABASE_URL")

        if env_dsn:
            self.dsn = env_dsn
        else:
            PGDATA_DIR.mkdir(parents=True, exist_ok=True)
            self._pg_server = embedded_postgres.get_server(str(PGDATA_DIR))
            atexit.register(self._shutdown_server)
            self.dsn = self._pg_server.get_uri()

        EMBED_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        try:
            self.model = TextEmbedding(
                model_name=model_name,
                cache_dir=str(EMBED_CACHE_DIR),
                local_files_only=True,
            )
        except Exception:
            self.model = TextEmbedding(
                model_name=model_name,
                cache_dir=str(EMBED_CACHE_DIR),
            )

    def _shutdown_server(self) -> None:
        if self._pg_server is not None:
            if hasattr(self._pg_server, "cleanup"):
                self._pg_server.cleanup()
            elif hasattr(self._pg_server, "stop"):
                self._pg_server.stop()

    def _connect(self) -> psycopg.Connection:
        conn = psycopg.connect(self.dsn)
        register_vector(conn)
        return conn

    def init_schema(self) -> None:
        sql = SCHEMA_FILE.read_text(encoding="utf-8")
        with psycopg.connect(self.dsn) as conn:
            conn.execute(sql)
            conn.commit()
        print("PostgreSQL schema + pgvector initialized.")

    def count_chunks(self) -> int:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM policy_chunks;")
                return int(cur.fetchone()[0])

    def ingest_chunks(self, batch_size: int = 64) -> None:
        if not CHUNKS_FILE.exists():
            raise FileNotFoundError(f"Missing chunks file: {CHUNKS_FILE}")

        chunks = [
            json.loads(line)
            for line in CHUNKS_FILE.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        print(f"Encoding and upserting {len(chunks)} chunks into PostgreSQL...")

        upsert_sql = """
            INSERT INTO policy_chunks (
                chunk_id, document_id, source_title, url, page_number,
                clause_id, all_clauses, effective_date, status, code_tags, content, embedding
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (chunk_id) DO UPDATE SET
                source_title = EXCLUDED.source_title,
                url = EXCLUDED.url,
                content = EXCLUDED.content,
                embedding = EXCLUDED.embedding,
                status = EXCLUDED.status,
                code_tags = EXCLUDED.code_tags
        """

        with self._connect() as conn:
            for i in range(0, len(chunks), batch_size):
                batch = chunks[i : i + batch_size]
                texts = [
                    f"{c.get('source_title', '')} | {c.get('clause_id', '')} | {c['content']}"
                    for c in batch
                ]
                vecs = list(self.model.embed(texts))

                rows = [
                    (
                        c["chunk_id"],
                        c["document_id"],
                        c["source_title"],
                        c["url"],
                        c.get("page_number"),
                        c.get("clause_id", "General"),
                        c.get("all_clauses", []),
                        c.get("effective_date"),
                        c.get("status", "current"),
                        c.get("code_tags", []),
                        c["content"],
                        vecs[j].tolist(),
                    )
                    for j, c in enumerate(batch)
                ]
                with conn.cursor() as cur:
                    cur.executemany(upsert_sql, rows)
                conn.commit()
                print(f"  Upserted {min(i + batch_size, len(chunks))}/{len(chunks)}")

    def search(
        self,
        query: str,
        rejection_code: str | None = None,
        top_k: int = 8,
        rrf_k: int = 60,
    ) -> list[dict[str, Any]]:
        full_query = f"{rejection_code or ''} {query}".strip()
        q_vec = list(self.model.embed([full_query]))[0].tolist()
        code_tag = rejection_code.upper() if rejection_code else ""
        candidate_limit = max(top_k * 4, 25)

        sql = """
            WITH semantic AS (
                SELECT chunk_id, ROW_NUMBER() OVER (ORDER BY embedding <=> %s::vector) AS r
                FROM policy_chunks
                LIMIT 50
            ),
            keyword AS (
                SELECT chunk_id, ROW_NUMBER() OVER (ORDER BY ts_rank_cd(tsv, websearch_to_tsquery('english', %s)) DESC) AS r
                FROM policy_chunks
                WHERE tsv @@ websearch_to_tsquery('english', %s)
                LIMIT 50
            ),
            fused AS (
                SELECT
                    COALESCE(s.chunk_id, k.chunk_id) AS chunk_id,
                    COALESCE(1.0 / (%s + s.r), 0.0)
                    + COALESCE(1.0 / (%s + k.r), 0.0)
                    + CASE WHEN %s <> '' AND %s = ANY(p.code_tags) THEN 0.05 ELSE 0.0 END
                    + CASE
                        WHEN p.source_title ILIKE ANY (ARRAY[
                            '%%grievance%%', '%%claims sop%%', '%%adjudication%%',
                            '%%hbp%%', '%%beneficiary%%', '%%anti-fraud%%'
                        ]) THEN 0.015
                        WHEN p.source_title ILIKE '%%tender%%' THEN -0.012
                        ELSE 0.0
                      END AS score
                FROM semantic s
                FULL OUTER JOIN keyword k ON s.chunk_id = k.chunk_id
                JOIN policy_chunks p ON p.chunk_id = COALESCE(s.chunk_id, k.chunk_id)
            )
            SELECT
                p.chunk_id, p.document_id, p.source_title, p.url, p.page_number,
                p.clause_id, p.effective_date, p.status, p.code_tags, p.content,
                ROUND(f.score::numeric, 15) AS score
            FROM fused f
            JOIN policy_chunks p ON p.chunk_id = f.chunk_id
            ORDER BY f.score DESC
            LIMIT %s
        """


        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    sql,
                    (q_vec, full_query, full_query, rrf_k, rrf_k, code_tag, code_tag, candidate_limit),
                )
                cols = [desc[0] for desc in cur.description]
                candidates = [dict(zip(cols, row)) for row in cur.fetchall()]

        results: list[dict[str, Any]] = []
        seen_text: set[str] = set()
        seen_pages: set[tuple[str, Any]] = set()
        doc_counts: dict[str, int] = {}

        for row in candidates:
            text_sig = " ".join(row["content"][:180].lower().split())
            page_sig = (row["document_id"], row.get("page_number"))
            doc_id = row["document_id"]

            if text_sig in seen_text or page_sig in seen_pages:
                continue
            if doc_counts.get(doc_id, 0) >= 2:
                continue

            seen_text.add(text_sig)
            seen_pages.add(page_sig)
            doc_counts[doc_id] = doc_counts.get(doc_id, 0) + 1
            results.append(row)

            if len(results) >= top_k:
                break

        return results


if __name__ == "__main__":
    retriever = PostgresHybridRetriever()
    retriever.init_schema()
    retriever.ingest_chunks()

    sample = "claim rejected missing discharge summary what is the grievance process"
    print(f"\nTop 5 PostgreSQL hybrid hits for: {sample!r}")
    for hit in retriever.search(sample, top_k=5):
        print(f"- [{hit['score']}] {hit['chunk_id']} | {hit['source_title']} (p.{hit['page_number']})")
        print(f"  {hit['content'][:160]}...\n")