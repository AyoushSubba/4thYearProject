import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import json
from pathlib import Path


SOURCE_URL = (
    "https://ayushmanbharat.haryana.gov.in/policy-guidelines/"
)


def fetch_page(url):

    headers = {
        "User-Agent": "Mozilla/5.0"
    }

    response = requests.get(
        url,
        headers=headers,
        timeout=30
    )

    response.raise_for_status()

    return response.text


def extract_pdf_links(html, base_url):

    soup = BeautifulSoup(html, "lxml")

    documents = []

    for link in soup.find_all("a", href=True):

        href = link["href"]

        full_url = urljoin(base_url, href)##Convert the relative url into the full url....

        parsed_url = urlparse(full_url)##breaks a url into different components..

        if parsed_url.path.lower().endswith(".pdf"):

            title = link.get_text(
                separator=" ",
                strip=True
            )

            if not title:##this ensures every pdf has a title..
                title = parsed_url.path.split("/")[-1]

            documents.append({
                "title": title,
                "url": full_url,
                "source": base_url,
                "file_type": "pdf"
            })

    return documents


def save_documents(documents):

    output_path = Path("data/metadata")

    output_path.mkdir(
        parents=True,
        exist_ok=True
    )

    file_path = output_path / "discovered_documents.json"

    with open(file_path, "w", encoding="utf-8") as file:

        json.dump(
            documents,
            file,
            indent=4,
            ensure_ascii=False
        )

    print(f"Saved {len(documents)} documents.")


def run_scraper():

    print("Starting PM-JAY document scraper...")

    html = fetch_page(SOURCE_URL)

    documents = extract_pdf_links(
        html,
        SOURCE_URL
    )

    save_documents(documents)

    #for document in documents:

        #print("\nTitle:", document["title"])
        #print("URL:", document["url"])

    print("\nScraping completed!")


if __name__ == "__main__":

    run_scraper()