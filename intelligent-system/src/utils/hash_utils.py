
import hashlib


def calculate_sha256(file_path):
    sha256 = hashlib.sha256()#create a hash sha object

    with open(file_path, "rb") as file:
        for chunk in iter(lambda: file.read(8192), b""):#read(8192)->Reads 8 KB at a time instead of loading the entire file into memory
            sha256.update(chunk)

    return sha256.hexdigest()

def calculate_url_id(url: str) -> str:
    normalized = url.strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]