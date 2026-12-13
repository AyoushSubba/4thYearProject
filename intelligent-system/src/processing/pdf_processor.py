import json
import re
from pathlib import Path
from pypdf import PdfReader

MANIFEST_FILE = Path("data/metadata/document_manifest.json")
RAW_DIR = Path("data/raw")
OUTPUT_FILE = Path("data/processed/chunks.jsonl")

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150

CLAUSE_RE = re.compile(
    r"(?:Clause|Section|Annexure|Para|Circular\s+No\.?)\s*[:\-]?\s*[A-Za-z0-9.\-/]+",
    re.IGNORECASE,
)
DATE_RE = re.compile(
    r"\b(?:\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{4}-\d{2}-\d{2})\b"
)
CODE_TAG_RE = re.compile(
    r"\b(?:REJ-[A-Z0-9-]+|ERR-[A-Z0-9-]+|HBP-[A-Z0-9-]+|14555|CGRMS|DGRC|SGRC|NGRC|PMAM|MEDCO|TMS)\b",
    re.IGNORECASE,
)

import re

DOT_LEADER_RE = re.compile(r"\.{4,}")


def is_toc_or_noise_chunk(text: str) -> bool:
    """Return True for Table of Contents or index-like chunks that hurt retrieval."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return True

    dot_leader_lines = sum(1 for line in lines if DOT_LEADER_RE.search(line))
    if dot_leader_lines >= 3 or (dot_leader_lines / len(lines)) >= 0.3:
        return True

    if "table of contents" in text.lower() and len(lines) >= 4:
        return True

    return False



def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()##Replace muiltiple shitespace in the text with a single space...


def split_with_overlap(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= size:
        return [] if is_toc_or_noise_chunk(text) else [text]

    chunks = []
    start = 0
    while start < len(text):
        end = start + size
        chunk_text = text[start:end].strip()
        if chunk_text and not is_toc_or_noise_chunk(chunk_text):
            chunks.append(chunk_text)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


def extract_metadata_tags(text: str, title: str) -> dict:
    clauses = CLAUSE_RE.findall(text)
    dates = DATE_RE.findall(text) or DATE_RE.findall(title)
    tags = sorted({t.upper() for t in CODE_TAG_RE.findall(f"{title} {text}")})##Find all the code for the title and the text and converts it to the uppercase and sort them in alphabetical order...

    combined_lower = f"{title} {text}".lower()
    status = "superseded" if "superseded" in combined_lower else "current"

    return {
        "clause_id": clauses[0] if clauses else "General",
        "effective_date": dates[0] if dates else None,
        "all_clauses":clauses,
        "status": status,
        "code_tags": tags,
    }


def process_all_pdfs() -> None:
    if not MANIFEST_FILE.exists():
        raise FileNotFoundError(f"Missing manifest: {MANIFEST_FILE}")

    manifest = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    total_docs = 0
    total_chunks = 0
    empty_pages = 0

    with open(OUTPUT_FILE, "w", encoding="utf-8") as out:
        for record in manifest:
            if record.get("status") != "active":
                continue

            pdf_path = RAW_DIR / record["filename"]
            if not pdf_path.exists():
                print(f"Skipping missing PDF: {record['filename']}")
                continue

            total_docs += 1
            try:
                reader = PdfReader(str(pdf_path))
            except Exception as exc:
                print(f"Failed to read {record['filename']}: {exc}")
                continue

            doc_chunk_idx = 0
            for page_num, page in enumerate(reader.pages, start=1):
                raw_text = page.extract_text() or ""
                cleaned = clean_text(raw_text)
                if not cleaned:
                    empty_pages += 1
                    continue

                for piece in split_with_overlap(cleaned):
                    doc_chunk_idx += 1
                    meta = extract_metadata_tags(piece, record["title"])
                    chunk_obj = {
                        "chunk_id": f"{record['document_id'][:12]}_p{page_num}_c{doc_chunk_idx}",
                        "document_id": record["document_id"],
                        "source_title": record["title"],
                        "url": record["url"],
                        "page_number": page_num,
                        "clause_id": meta["clause_id"],
                        "all_clauses": meta["all_clauses"],
                        "effective_date": meta["effective_date"],
                        "status": meta["status"],
                        "code_tags": meta["code_tags"],
                        "content": piece,
                    }
                    out.write(json.dumps(chunk_obj, ensure_ascii=False) + "\n")
                    total_chunks += 1

    print("\n========== PROCESSING SUMMARY ==========")
    print(f"Active PDFs processed : {total_docs}")
    print(f"Total chunks written  : {total_chunks}")
    print(f"Empty/scanned pages   : {empty_pages}")
    print(f"Output file           : {OUTPUT_FILE}")
    print("========================================")


if __name__ == "__main__":
    process_all_pdfs()