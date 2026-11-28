import json
import hashlib

from pathlib import Path

INPUT_FILE = Path("data/metadata/discovered_documents.json")

OUTPUT_FILE = Path(
    "data/metadata/discovered_documents_unique.json"
)


def generate_document_id(url):
    return hashlib.sha256(
        url.encode("utf-8")
    ).hexdigest()


def deduplicate_documents():

    with open(INPUT_FILE, "r", encoding="utf-8") as file:
        documents = json.load(file)

    unique_documents = {}

    for document in documents:

        url = document["url"]

        if url not in unique_documents:

            unique_documents[url] = {
                "document_id": generate_document_id(url),
                "title": document["title"],
                "url": url,
                "title_variants": [document["title"]]
            }

        else:

            title = document["title"]

            if title not in unique_documents[url]["title_variants"]:
                unique_documents[url]["title_variants"].append(title)

    result = list(unique_documents.values())

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(
            result,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("Deduplication completed!")
    print("Original documents:", len(documents))
    print("Unique documents:", len(result))
    print("Duplicates removed:", len(documents) - len(result))
    print("Output:", OUTPUT_FILE)


if __name__ == "__main__":
    deduplicate_documents()