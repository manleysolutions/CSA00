#!/usr/bin/env python3
import re
import requests
from bs4 import BeautifulSoup

INSEEGO_URLS = [
    "http://192.168.1.1/status.html",
    "http://192.168.1.1/index.html",
    "http://192.168.1.1/overview.html",
    "http://192.168.1.1/home.html"
]

USERNAME = "admin"
PASSWORD = "admin"

def discover_imei():
    session = requests.Session()
    session.auth = (USERNAME, PASSWORD)

    for url in INSEEGO_URLS:
        try:
            print(f"🔍 Checking {url}...")
            r = session.get(url, timeout=5)
            if r.status_code != 200:
                print(f"⚠️  Skipping {url} (HTTP {r.status_code})")
                continue

            # Parse HTML
            soup = BeautifulSoup(r.text, "html.parser")
            text_content = soup.get_text(" ", strip=True)

            # Regex for IMEI (15 digits)
            imeis = re.findall(r"\b\d{15}\b", text_content)
            if imeis:
                print(f"✅ IMEI found: {imeis[0]}")
                return imeis[0]

            # If not in text, try raw HTML
            imeis = re.findall(r"\b\d{15}\b", r.text)
            if imeis:
                print(f"✅ IMEI found in HTML: {imeis[0]}")
                return imeis[0]

        except Exception as e:
            print(f"❌ Error querying {url}: {e}")

    print("❌ IMEI not found in any known pages.")
    return None


if __name__ == "__main__":
    imei = discover_imei()
    if imei:
        print(f"📶 Device IMEI: {imei}")
    else:
        print("🚫 Unable to discover IMEI. Consider using the Connect API fallback.")
