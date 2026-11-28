import requests
from bs4 import BeautifulSoup   
from urllib.parse import urljoin    
base_url="https://toscrape.com/"

url="https://toscrape.com"

response = requests.get(url)

soup = BeautifulSoup(response.text, "html.parser")
links = soup.find_all("a")
print(links)
for link in links:
    href=link.get("href")

    full_url=urljoin(base_url,href)
    print(full_url)
#print(full_url)


#print(response.text)