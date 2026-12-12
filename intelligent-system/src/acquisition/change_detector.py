
import json
import shutil
import hashlib
import requests

from pathlib import Path
from datetime import datetime, timezone

from src.utils.hash_utils import calculate_sha256

METADATA_FILE = Path(
    "data/metadata/discovered_documents_unique.json"
)

DISCOVERY_RUN_FILE = Path(
    "data/metadata/discovery_run.json"
)

MANIFEST_FILE = Path(
    "data/metadata/document_manifest.json"
)

AUDIT_FILE = Path(
    "data/metadata/change_detection_audit.jsonl"
)

DOWNLOAD_DIR = Path("data/raw")

VERSION_DIR = Path("data/raw/versions")

CHUNK_SIZE = 1024 * 1024

def current_time():
    return datetime.now(timezone.utc).isoformat()

def load_json(path):

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)

def save_manifest(manifest):

    MANIFEST_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temp_file = MANIFEST_FILE.with_suffix(".tmp")

    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(
            manifest,
            file,
            indent=4,
            ensure_ascii=False
        )

    temp_file.replace(MANIFEST_FILE)

def save_audit_log(stats, missing_documents, run_id, run_time):

    AUDIT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    audit_record = {
        "run_time": run_time,
        "discovery_run_id": run_id,
        "statistics": stats,
        "missing_documents": missing_documents
    }

    with open(AUDIT_FILE, "a", encoding="utf-8") as file:

        file.write(
            json.dumps(audit_record, ensure_ascii=False) + "\n"
        )

def download_remote_pdf(
    session,
    url,
    temp_path,
    old_record=None
):

    headers = {}

    if old_record:

        if old_record.get("etag"):
            headers["If-None-Match"] = old_record["etag"]

        if old_record.get("last_modified"):
            headers["If-Modified-Since"] = (
                old_record["last_modified"]
            )

    with session.get(
        url,
        headers=headers,
        timeout=(15, 120),
        stream=True
    ) as response:

        if response.status_code == 304:
            return "not_modified", None, response.headers

        response.raise_for_status()

        sha256 = hashlib.sha256()

        first_chunk = True

        with open(temp_path, "wb") as file:

            for chunk in response.iter_content(
                chunk_size=CHUNK_SIZE
            ):

                if not chunk:
                    continue

                if first_chunk:

                    if not chunk.startswith(b"%PDF-"):
                        raise ValueError(
                            "Remote content is not a valid PDF."
                        )

                    first_chunk = False

                sha256.update(chunk)
                file.write(chunk)

        if first_chunk:
            raise ValueError("Remote PDF is empty.")

        return "downloaded", sha256.hexdigest(), response.headers

def save_previous_version(local_path, document_id, old_hash):

    if not local_path.exists():
        return None

    VERSION_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    version_path = VERSION_DIR / (
        f"{document_id}__{old_hash}.pdf"
    )

    if not version_path.exists():

        shutil.copy2(
            local_path,
            version_path
        )

    return version_path.name

def update_server_metadata(record, headers):##headers ->the details of the file given by the server...

    if headers.get("ETag"):#Checks whether the headers has etag...
        record["etag"] = headers["ETag"]##if the header has etag then put that etag into the record's etag...

    if headers.get("Last-Modified"):
        record["last_modified"] = headers["Last-Modified"]

def detect_changes():

    print("Starting PM-JAY change detection...")

    documents = load_json(METADATA_FILE)
    discovery_run = load_json(DISCOVERY_RUN_FILE)
    manifest = load_json(MANIFEST_FILE) if MANIFEST_FILE.exists() else []

    if not documents:
        raise ValueError("Discovery list is empty.")

    if discovery_run.get("status") != "success":
        raise ValueError("Discovery run was not successful.")

    run_id = discovery_run["run_id"]

    if len(documents) != discovery_run["document_count"]:
        raise ValueError(
            "Discovery document count does not match run metadata."
        )

    discovered_ids = {
        document["document_id"]
        for document in documents
    }

    if len(discovered_ids) != len(documents):
        raise ValueError("Duplicate document IDs detected.")

    manifest_by_id = {
        record["document_id"]: record
        for record in manifest
    }

    run_time = current_time()

    DOWNLOAD_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    VERSION_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    stats = {
        "checked": 0,
        "unchanged": 0,
        "modified": 0,
        "new": 0,
        "restored": 0,
        "failed": 0,
        "missing": 0,
        "reactivated": 0
    }

    with requests.Session() as session:

        session.headers.update({
            "User-Agent": "Mozilla/5.0"
        })

        for document in documents:

            document_id = document["document_id"]
            url = document["url"]

            filename = f"{document_id}.pdf"

            local_path = DOWNLOAD_DIR / filename
            temp_path = DOWNLOAD_DIR / f"{document_id}.tmp"

            old_record = manifest_by_id.get(document_id)

            print("\nChecking:", document["title"])

            try:

                # Do not use conditional requests if the local file
                # is missing: we need to restore it.
                request_record = old_record

                if old_record and not local_path.exists():
                    request_record = None

                status, new_hash, response_headers = (
                    download_remote_pdf(
                        session,
                        url,
                        temp_path,
                        request_record
                    )
                )

                if status == "not_modified":

                    print("UNCHANGED: HTTP 304")

                    stats["unchanged"] += 1

                elif old_record is None:

                    temp_path.replace(local_path)

                    new_record = {
                        "document_id": document_id,
                        "title": document["title"],
                        "title_variants": document.get(
                            "title_variants", []
                        ),
                        "url": url,
                        "source": document.get("source"),
                        "filename": filename,
                        "sha256": new_hash,
                        "size_bytes": local_path.stat().st_size,
                        "last_checked": run_time,
                        "etag": None,
                        "last_modified": None,
                        "status": "active",
                        "last_seen_in_discovery": run_time,
                        "missing_observations": 0,
                        "missing_since": None,
                        "last_missing_observation_run_id": None
                    }

                    update_server_metadata(
                        new_record,
                        response_headers
                    )

                    manifest.append(new_record)

                    manifest_by_id[document_id] = new_record

                    stats["new"] += 1

                    print("NEW: Document registered.")

                else:

                    old_hash = old_record["sha256"]

                    if new_hash == old_hash:

                        if not local_path.exists():

                            temp_path.replace(local_path)

                            stats["restored"] += 1

                            print("RESTORED: Local PDF recovered.")

                        else:

                            temp_path.unlink()

                            stats["unchanged"] += 1

                            print("UNCHANGED: SHA-256 matches.")

                    else:

                        previous_version = save_previous_version(
                            local_path,
                            document_id,
                            old_hash
                        )

                        temp_path.replace(local_path)

                        old_record["sha256"] = new_hash

                        old_record["size_bytes"] = (
                            local_path.stat().st_size
                        )

                        stats["modified"] += 1

                        print("MODIFIED: New version saved.")

                        if previous_version:
                            print(
                                "Previous version:",
                                previous_version
                            )

                    old_record["title"] = document["title"]

                    old_record["title_variants"] = document.get(
                        "title_variants", []
                    )

                    old_record["source"] = document.get("source")

                    old_record["last_checked"] = run_time

                    update_server_metadata(
                        old_record,
                        response_headers
                    )

                # A document present in this successful discovery
                # is active again.
                record = manifest_by_id.get(document_id)

                if record:

                    if record.get("status") != "active":
                        stats["reactivated"] += 1

                    record["status"] = "active"
                    record["last_seen_in_discovery"] = (
                        discovery_run["completed_at"]
                    )

                    record["missing_observations"] = 0
                    record["missing_since"] = None

                stats["checked"] += 1

            except Exception as error:

                stats["failed"] += 1

                print("FAILED:", error)

            finally:

                temp_path.unlink(missing_ok=True)

    # Track previously known documents absent from this discovery.
    missing_documents = []

    for record in manifest:

        document_id = record["document_id"]

        if document_id in discovered_ids:
            continue

        # Increment at most once per successful discovery run.
        if record.get(
            "last_missing_observation_run_id"
        ) != run_id:

            record["missing_observations"] = (
                record.get("missing_observations", 0) + 1
            )

            record["last_missing_observation_run_id"] = run_id

            record["missing_since"] = (
                record.get("missing_since") or run_time
            )

        record["status"] = "not_seen_in_latest_discovery"

        stats["missing"] += 1

        missing_documents.append({
            "document_id": document_id,
            "title": record["title"],
            "missing_observations": record["missing_observations"]
        })

    # Persist all changes.
    save_manifest(manifest)

    save_audit_log(
        stats,
        missing_documents,
        run_id,
        run_time
    )

    print("\n========== CHANGE DETECTION SUMMARY ==========")

    for key, value in stats.items():
        print(f"{key}: {value}")

    print("Audit log:", AUDIT_FILE)

    print("==============================================")

    return stats

if __name__ == "__main__":
    detect_changes()
