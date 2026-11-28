
import json
import hashlib
import requests

from pathlib import Path
from datetime import datetime, timezone

from src.acquisition.downloader import create_filename


METADATA_FILE = Path("data/metadata/discovered_documents.json")
MANIFEST_FILE = Path("data/metadata/document_manifest.json")

DOWNLOAD_DIR = Path("data/raw")
VERSION_DIR = Path("data/raw/versions")

TEST_LIMIT = None


def calculate_remote_hash(url, temp_path):

    sha256 = hashlib.sha256()
    headers = {"User-Agent": "Mozilla/5.0"}

    with requests.get(
        url,
        headers=headers,
        timeout=60,
        stream=True
    ) as response:

        response.raise_for_status()

        first_chunk = True

        with open(temp_path, "wb") as file:

            for chunk in response.iter_content(chunk_size=8192):

                if not chunk:
                    continue

                if first_chunk:
                    if not chunk.startswith(b"%PDF"):
                        raise ValueError("Downloaded content is not a PDF")
                    first_chunk = False

                sha256.update(chunk)
                file.write(chunk)

        if first_chunk:
            raise ValueError("Downloaded file is empty")

    return sha256.hexdigest()


def detect_changes():

    with open(METADATA_FILE, "r", encoding="utf-8") as file:
        documents = json.load(file)

    with open(MANIFEST_FILE, "r", encoding="utf-8") as file:
        manifest = json.load(file)

    manifest_by_url = {
        item["url"]: item for item in manifest
    }

    VERSION_DIR.mkdir(parents=True, exist_ok=True)

    for index, document in enumerate(
        documents[:TEST_LIMIT], start=1
    ):

        url = document["url"]

        filename = create_filename(
            document["title"], index
        )

        local_path = DOWNLOAD_DIR / filename
        temp_path = DOWNLOAD_DIR / f"{filename}.tmp"

        try:

            print(f"\nChecking: {filename}")

            if url not in manifest_by_url:
                print("NEW DOCUMENT: Not in manifest yet")
                continue

            new_hash = calculate_remote_hash(url, temp_path)

            old_record = manifest_by_url[url]
            old_hash = old_record["sha256"]

            if new_hash == old_hash:

                print("UNCHANGED: Document is identical")
                temp_path.unlink()

            else:

                print("MODIFIED: Document has changed")

                if local_path.exists():

                    version_name = (
                        f"{local_path.stem}__{old_hash[:12]}.pdf"
                    )

                    version_path = VERSION_DIR / version_name

                    local_path.replace(version_path)

                    print(f"Previous version saved: {version_name}")

                temp_path.replace(local_path)

                old_record["sha256"] = new_hash
                old_record["size_bytes"] = local_path.stat().st_size

            old_record["last_checked"] = (
                datetime.now(timezone.utc).isoformat()
            )

        except Exception as error:

            print(f"Could not check {filename}: {error}")

            if temp_path.exists():
                temp_path.unlink()

    with open(MANIFEST_FILE, "w", encoding="utf-8") as file:
        json.dump(manifest, file, indent=4, ensure_ascii=False)

    print("\nChange detection test completed.")


if __name__ == "__main__":
    detect_changes()
