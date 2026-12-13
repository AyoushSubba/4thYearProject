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
    "https://hem.nha.gov.in/",
]

DIRECT_PDF_URLS = [
    {
        "title": "AB-PMJAY Grievance Redressal Guidelines (NHA)",
        "url": "https://hem.nha.gov.in/GrievanceRedressal.pdf",
        "source": "https://hem.nha.gov.in/",
    },
    {
        "title": "National Health Benefit Package (HBP 2.2) User Guidelines (NHA)",
        "url": "https://hem.nha.gov.in/HBP.pdf",
        "source": "https://hem.nha.gov.in/",
    },
    {
        "title": "AB-PMJAY Document & Claims SOP (NHA)",
        "url": "https://hem.nha.gov.in/DocumentSOP.pdf",
        "source": "https://hem.nha.gov.in/",
    },
    {
        "title": "AB-PMJAY Anti-Fraud Guidelines (NHA)",
        "url": "https://hem.nha.gov.in/AntiFraudGuidelines.pdf",
        "source": "https://hem.nha.gov.in/",
    },
    {
        "title": "AB-PMJAY Beneficiary Identification Guidelines (NHA)",
        "url": "https://hem.nha.gov.in/BeneficiaryIdentification.pdf",
        "source": "https://hem.nha.gov.in/",
    },
    {
        "title": "NHA Claim Adjudication FAQs",
        "url": "https://cdnbbsr.s3waas.gov.in/s3169779d3852b32ce8b1a1724dbf5217d/uploads/2024/09/20240925185541293.pdf",
        "source": "https://nha.gov.in/",
    },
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

import re

def clean_link_title(raw_title: str, fallback_filename: str) -> str:
    cleaned = re.sub(r"\s*\(PDF[^)]*\)", "", raw_title, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bDownload\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -–|")
    return cleaned or fallback_filename

def extract_pdf_links(html: str, base_url: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    documents = []

    for link in soup.find_all("a", href=True):
        full_url = urljoin(base_url, link["href"])
        parsed = urlparse(full_url)

        if parsed.path.lower().endswith(".pdf"):
            raw_title = link.get_text(separator=" ", strip=True) or parsed.path.split("/")[-1]
            title=clean_link_title(raw_title,parsed.path.split("/")[-1])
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
    by_id: dict[str, dict] = {}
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
        elif title not in by_id[doc_id]["title_variants"]:
            by_id[doc_id]["title_variants"].append(title)

    return list(by_id.values())


def run_scraper() -> None:
    print("Starting PM-JAY document scraper...")
    all_documents: list[dict] = []

    for item in DIRECT_PDF_URLS:
        all_documents.append(
            {
                "title": item["title"],
                "url": item["url"],
                "source": item["source"],
                "file_type": "pdf",
            }
        )

    for url in SOURCE_URLS:
        print(f"Fetching: {url}")
        try:
            html = fetch_page(url)
            docs = extract_pdf_links(html, url)
            print(f"  Found {len(docs)} PDF links.")
            all_documents.extend(docs)
        except Exception as exc:
            print(f"  WARNING: Failed to scrape {url}: {exc}")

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

