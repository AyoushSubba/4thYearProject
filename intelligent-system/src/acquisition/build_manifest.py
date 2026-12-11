import json
from datetime import datetime, timezone
from pathlib import Path

from src.utils.hash_utils import calculate_sha256

UNIQUE_FILE = Path("data/metadata/discovered_documents_unique.json")
MANIFEST_FILE = Path("data/metadata/document_manifest.json")
DOWNLOAD_DIR = Path("data/raw")


def build_manifest() -> None:
    documents = json.loads(UNIQUE_FILE.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc).isoformat()
    manifest = []

    for doc in documents:
        doc_id = doc["document_id"]
        filename = f"{doc_id}.pdf"
        file_path = DOWNLOAD_DIR / filename

        if not file_path.exists():
            continue

        manifest.append(
            {
                "document_id": doc_id,
                "title": doc["title"],
                "title_variants": doc.get("title_variants", []),
                "url": doc["url"],
                "source": doc.get("source"),
                "filename": filename,
                "sha256": calculate_sha256(file_path),
                "size_bytes": file_path.stat().st_size,
                "last_checked": now,
                "etag": None,
                "last_modified": None,
                "status": "active",
                "last_seen_in_discovery": now,
                "missing_observations": 0,
                "missing_since": None,
                "last_missing_observation_run_id": None,
            }
        )

    MANIFEST_FILE.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_FILE.write_text(
        json.dumps(manifest, indent=4, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Manifest built: {len(manifest)} local documents.")


if __name__ == "__main__":
    build_manifest()
