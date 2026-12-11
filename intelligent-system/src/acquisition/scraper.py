import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from src.utils.hash_utils import calculate_url_id

SOURCE_URLS = [
    "https://ayushmanbharat.haryana.gov.in/policy-guidelines/",
]

META_DIR = Path("data/metadata")
RAW_DISCOVERY_FILE = META_DIR / "discovered_documents.json"
UNIQUE_DISCOVERY_FILE = META_DIR / "discovered_documents_unique.json"
DISCOVERY_RUN_FILE = META_DIR / "discovery_run.json"


def fetch_page(url: str) -> str:
    headers = {"User-Agent": "Mozilla/5.0"}
    response = requests.get(url, headers=headers, timeout=30)
    response.raise_for_status()
    return response.text


def extract_pdf_links(html: str, base_url: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    documents = []

    for link in soup.find_all("a", href=True):##Finds only <a> tags which has href attribute....
        full_url = urljoin(base_url, link["href"])
        parsed = urlparse(full_url)

        if parsed.path.lower().endswith(".pdf"):
            title = link.get_text(separator=" ", strip=True) or parsed.path.split("/")[-1]
            documents.append(
                {
                    "title": title,
                    "url": full_url,
                    "source": base_url,
                    "file_type": "pdf",
                }
            )

    return documents


def deduplicate(docs: list[dict]) -> list[dict]:
    by_id: dict[str, dict] = {}##to Store the unique ids ..
    for item in docs:
        url = item["url"]
        doc_id = calculate_url_id(url)
        title = item["title"]

        if doc_id not in by_id:
            by_id[doc_id] = {
                "document_id": doc_id,
                "title": title,
                "url": url,
                "source": item.get("source"),
                "title_variants": [title],
            }
        elif title not in by_id[doc_id]["title_variants"]:##yedi same document ho tara title motai arkoi ho vane , title variants ma halxa!!!..
            by_id[doc_id]["title_variants"].append(title)

    return list(by_id.values())


def run_scraper() -> None:
    print("Starting PM-JAY document scraper...")
    all_documents: list[dict] = []

    for url in SOURCE_URLS:
        print(f"Fetching: {url}")
        html = fetch_page(url)
        docs = extract_pdf_links(html, url)
        print(f"  Found {len(docs)} PDF links.")
        all_documents.extend(docs)

    unique_docs = deduplicate(all_documents)

    META_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DISCOVERY_FILE.write_text(
        json.dumps(all_documents, indent=4, ensure_ascii=False), encoding="utf-8"
    )
    UNIQUE_DISCOVERY_FILE.write_text(
        json.dumps(unique_docs, indent=4, ensure_ascii=False), encoding="utf-8"
    )

    run_meta = {
        "run_id": f"run_{uuid.uuid4().hex[:12]}",
        "status": "success",
        "document_count": len(unique_docs),
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }
    DISCOVERY_RUN_FILE.write_text(
        json.dumps(run_meta, indent=4, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Saved {len(all_documents)} raw -> {len(unique_docs)} unique documents.")
    print(f"Recorded discovery run: {run_meta['run_id']}")


if __name__ == "__main__":
    run_scraper()
    
