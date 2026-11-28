
import json
from pathlib import Path
from datetime import datetime, timezone

from src.utils.hash_utils import calculate_sha256
from src.acquisition.downloader import create_filename


METADATA_FILE = Path("data/metadata/discovered_documents.json")
MANIFEST_FILE = Path("data/metadata/document_manifest.json")
DOWNLOAD_DIR = Path("data/raw")


def build_manifest():

    with open(METADATA_FILE, "r", encoding="utf-8") as file:
        documents = json.load(file)

    manifest = []

    for index, document in enumerate(documents, start=1):

        filename = create_filename(document["title"], index)
        file_path = DOWNLOAD_DIR / filename

        if not file_path.exists():
            print(f"Missing: {filename}")
            continue

        file_hash = calculate_sha256(file_path)

        record = {
            "title": document["title"],
            "url": document["url"],
            "filename": filename,
            "sha256": file_hash,
            "size_bytes": file_path.stat().st_size,
            "last_checked": datetime.now(timezone.utc).isoformat()
        }

        manifest.append(record)

        print(f"Processed: {filename}")

    MANIFEST_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(MANIFEST_FILE, "w", encoding="utf-8") as file:
        json.dump(manifest, file, indent=4, ensure_ascii=False)

    print(f"\nManifest created: {len(manifest)} documents")


if __name__ == "__main__":
    build_manifest()
