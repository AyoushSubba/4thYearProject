
import requests
import json
from pathlib import Path
from urllib.parse import urlparse, unquote
import re


METADATA_FILE = Path("data/metadata/discovered_documents.json")
DOWNLOAD_DIR = Path("data/raw")


def load_metadata():
    with open(METADATA_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def create_filename(title, index):
    filename = unquote(title)

    filename = re.sub(r'[\\/*?:"<>|]', "", filename)
    filename = re.sub(r"\s+", "_", filename).strip("_")

    if not filename.lower().endswith(".pdf"):
        filename += ".pdf"

    return f"{index}_{filename}"


def download_pdf(url, destination):
    headers = {"User-Agent": "Mozilla/5.0"}

    try:
        response = requests.get(
            url,
            headers=headers,
            timeout=60,
            stream=True
        )

        response.raise_for_status()

        first_chunk = next(
            response.iter_content(chunk_size=8192),
            b""
        )

        if not first_chunk.startswith(b"%PDF"):
            print(f"Not a valid PDF: {url}")
            return False

        with open(destination, "wb") as file:
            file.write(first_chunk)

            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    file.write(chunk)

        print(f"Downloaded: {destination.name}")
        return True

    except requests.RequestException as error:
        print(f"Download failed: {url}")
        print("Reason:", error)
        return False


def run_downloader():
    print("Starting PDF downloader...")

    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

    documents = load_metadata()

    successful = 0

    for index, document in enumerate(documents, start=1):
        url = document["url"]

        filename = create_filename(
            document["title"],
            index
        )

        destination = DOWNLOAD_DIR / filename

        if destination.exists():
            print(f"Already downloaded: {filename}")
            continue

        if download_pdf(url, destination):
            successful += 1

    print(f"\nDownload completed.")
    print(f"Successfully downloaded: {successful}")


if __name__ == "__main__":
    run_downloader()
