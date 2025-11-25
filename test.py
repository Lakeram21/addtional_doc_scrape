#!/usr/bin/env python3
# rsonline_partnumber_testing.py

import os
import requests
import pandas as pd

# ------------------------------
# Configuration
# ------------------------------
OUTPUT_DIR = "output"
os.makedirs(OUTPUT_DIR, exist_ok=True)

COOKIES = {
    'envMode': 'Live Mode',
    'form_key': 'dM2rxdGorP9qzaFz',
    'PHPSESSID': 'ef5dc0c47e68404545c7903771c90e73',
    'gbi_visitorId': 'a451fef4d47e9a3801635d232e558590',
    'datadome': 'GHK3tkGnRBOVYxGKZ5VAKnzb168_bMPx7ARozkTDKEm3FpD25ect5UKTfrTel8kHOnr4J2J~bF29xDC41wjzHgdiqyCIpI5SK3i7d2bEZ5atQxVC8vTLb1hYJ_R1yLx6',
}

HEADERS = {
    'accept': 'application/json, text/plain, */*',
    'accept-language': 'en-US,en;q=0.7',
    'referer': 'https://us.rs-online.com/',
    'sec-ch-ua': '"Chromium";v="142", "Brave";v="142", "Not_A Brand";v="99"',
    'sec-ch-ua-platform': '"Windows"',
    'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36',
    'x-requested-with': 'XMLHttpRequest',
}

# ------------------------------
# Parameters for testing
# ------------------------------
PART_NUMBER = "1400Y05"  # <-- change this to test any part number
LIMIT = 2  # number of pages to fetch for testing

# ------------------------------
# Session Setup
# ------------------------------
session = requests.Session()
session.headers.update(HEADERS)
session.cookies.update(COOKIES)

# ------------------------------
# Helper Functions
# ------------------------------
def get_search_endpoint(part_number: str, page_num: int = 1):
    """Fetch search results for a given part number and page."""
    session.headers.update({
        'referer': f'https://us.rs-online.com/catalogsearch/result/?q={part_number}&page={page_num}'
    })
    session.params.update({'page': str(page_num)})
    url = 'https://us.rs-online.com/groupby/search/endpoint'
    response = session.get(url, params={'query': part_number, 'page_size': '20', 'in_stock': '0'})
    return response

def save_check_id(id_value, filename=f"{OUTPUT_DIR}/ids.txt"):
    """Check if ID already saved; if not, append it."""
    try:
        with open(filename, "r") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        lines = []

    if str(id_value) in lines:
        return False

    with open(filename, "a") as f:
        f.write(str(id_value) + "\n")
    return True

# ------------------------------
# Testing Section
# ------------------------------
if __name__ == "__main__":
    all_data = []
    page_num_errors = []

    print(f"Testing search for part number: {PART_NUMBER}")

    # Test fetching multiple pages
    for page_num in range(1, LIMIT + 1):
        print(f"\nFetching page {page_num} ...")
        response = get_search_endpoint(PART_NUMBER, page_num)
        print("Response status:", response.status_code)

        try:
            data = response.json()
            records = data.get('records', [])
            print(f"Number of records on page {page_num}: {len(records)}")

            for record in records:
                allMeta = record.get('allMeta', {})
                id = allMeta.get('id')
                if id and save_check_id(id):
                    allMeta['page_num'] = page_num
                    all_data.append(allMeta)

        except Exception as e:
            print(f"Error parsing page {page_num}: {e}")
            page_num_errors.append(page_num)

    # Inspect results
    df = pd.DataFrame(all_data)
    print("\nData shape:", df.shape)
    if not df.empty:
        print(df.head())

    # Save test CSV
    test_output_file = f"{OUTPUT_DIR}/test_partnumber_{PART_NUMBER}.csv"
    df.to_csv(test_output_file, index=False)
    print(f"\nSaved test CSV to {test_output_file}")
    print("Pages with errors:", page_num_errors)
