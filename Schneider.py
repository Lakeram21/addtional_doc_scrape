from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException
import pandas as pd
import json
import time
import re
import os
import shutil

# --------------------------
# Config
# --------------------------
sku_file = "addtional_doc_scrape\\Schneider_sku.xlsx"
json_file = "addtional_doc_scrape\\Schneider.json"
json_file_2 = "addtional_doc_scrape\\Schneider_2.json"
csv_file = "addtional_doc_scrape\\Schneider.csv"
MAX_RETRIES = 3
PAGE_LOAD_TIMEOUT = 30

# --------------------------
# Load SKU list
# --------------------------
df_skus = pd.read_excel(sku_file)
skus = df_skus['Sku'].astype(str).tolist()

# --------------------------
# Load prior progress
# --------------------------
results = []
completed_skus_1 = set()


if os.path.exists(json_file):
    try:
        with open(json_file, "r", encoding="utf-8") as f:
            results = json.load(f)
        completed_skus_1 = {r.get("sku") for r in results if "sku" in r}
        print(f"Loaded {len(completed_skus_1)} completed SKUs from {json_file}.")
    except json.JSONDecodeError:
        print("⚠️ JSON corrupted. Backing up and starting fresh.")
        shutil.copy(json_file, json_file + ".corrupt_backup")
        results = []
        completed_skus_1 = set()

completed_skus_2 = set()
if os.path.exists(json_file_2):
    try:
        with open(json_file_2, "r", encoding="utf-8") as f:
            results = json.load(f)
        completed_skus_2 = {r.get("sku") for r in results if "sku" in r}
        print(f"Loaded {len(completed_skus_2)} completed SKUs from {json_file_2}.")
    except json.JSONDecodeError:
        print("⚠️ JSON corrupted. Backing up and starting fresh.")
        shutil.copy(json_file, json_file + ".corrupt_backup")
        results = []
        completed_skus_2 = set()

completed_skus = completed_skus_1.union(completed_skus_2)


# --------------------------
# Selenium setup
# --------------------------
options = webdriver.ChromeOptions()
# options.add_argument("--headless")  # Uncomment for headless mode
options.add_argument("--disable-gpu")
options.add_argument("--window-size=1920,1080")

driver = webdriver.Chrome(options=options)

# --------------------------
# Util Functions
# --------------------------
def sanitize_filename(name):
    return re.sub(r'[\\/*?:"<>|]', "_", name)

def save_progress():
    """Atomic save to prevent corruption."""
    tmp_file = json_file_2 + ".tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=4)
    os.replace(tmp_file, json_file_2)

def safe_get(url, retries=MAX_RETRIES):
    """Load with retries & webdriver recovery."""
    global driver
    for attempt in range(1, retries + 1):
        try:
            driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT)
            driver.get(url)
            return True
        except TimeoutException:
            print(f"⏱ Timeout loading {url} (attempt {attempt})")
            try:
                driver.execute_script("window.stop();")
            except:
                pass
        except WebDriverException as e:
            print(f"⚠ WebDriver error: {e}. Restarting...")
            try:
                driver.quit()
            except:
                pass
            driver = webdriver.Chrome(options=options)
        time.sleep(2)
    print(f"❌ FAILED to load {url} after {retries} attempts.")
    return False

# --------------------------
# JSON ATTRIBUTE SCRAPER
# --------------------------
def get_documents_from_pes_asset_bar(driver):
    """Extract all document links from <pes-asset-bar-and-related-products> JSON attribute."""
    docs = []

    try:
        try:
            outer_host = WebDriverWait(driver, 15).until(
                EC.presence_of_element_located((By.TAG_NAME, "pes-asset-bar-and-related-products"))
            )
            data_json = driver.execute_script("return arguments[0].getAttribute('plain-asset-bar')", outer_host)
        except:
            outer_host = WebDriverWait(driver, 15).until(
                EC.presence_of_element_located((By.TAG_NAME, "pes-app-spryker-pdp"))
            )
            data_json = driver.execute_script("return arguments[0].getAttribute('plain-all-data')", outer_host)

        # Get the JSON attribute
        # data_json = driver.execute_script("return arguments[0].getAttribute('plain-asset-bar')", outer_host)
        if not data_json:
            print("⚠ No plain-asset-bar attribute found.")
            return docs
# plain-all-data
        data = json.loads(data_json)
        documents = data.get("documents", [])
        if documents == []:
            documents = data.get("assetBarRelatedProducts", {}).get("assetBar", {}).get("documents", [])

        for doc in documents:
            doc_title = doc.get("title")
            doc_type = doc.get("documentType")
            doc_url = doc.get("url")

            # Handle nested files (like CAD)
            if doc.get("files"):
                for file in doc["files"]:
                    file_label = file.get("label")
                    file_url = file.get("url")
                    docs.append({
                        "title": f"{doc_title} - {file_label}" if file_label else doc_title,
                        "type": doc_type,
                        "link": file_url
                    })
            else:
                docs.append({
                    "title": doc_title,
                    "type": doc_type,
                    "link": doc_url
                })

    except TimeoutException:
        print("❗ No <pes-asset-bar-and-related-products> found on page.")
    except Exception as e:
        print(f"❗ JSON extraction error: {e}")

    return docs

# --------------------------
# MAIN SCRAPE LOOP
# --------------------------
for index, sku in enumerate(skus, start=1):

    sku_clean = sku.strip().replace("Schneider ", "")

    if sku_clean in completed_skus:
        print(f"[{index}/{len(skus)}] SKU {sku_clean} already done. Skipping.")
        continue

    print(f"\n[{index}/{len(skus)}] Scraping SKU: {sku_clean}")

    url = f"https://www.se.com/us/en/product/{sku_clean}"

    if not safe_get(url):
        print(f"Skipping {sku_clean} — page cannot load.")
        continue

    # Extract document list
    documents = get_documents_from_pes_asset_bar(driver)

    result = {
        "sku": sku_clean,
        "url": url,
        "documents": documents
    }

    results.append(result)
    completed_skus.add(sku_clean)

    # Save JSON after every SKU
    save_progress()
    print(f"💾 Saved progress for SKU {sku_clean} ({index}/{len(skus)})")

# Final save
save_progress()
print("\n✅ DONE — All SKUs processed.")

# Export CSV
rows = []
for r in results:
    sku = r["sku"]
    url = r["url"]
    for doc in r.get("documents", []):
        rows.append({
            "sku": sku,
            "product_url": url,
            "document_title": doc.get("title"),
            "document_type": doc.get("type"),
            "document_link": doc.get("link")
        })

pd.DataFrame(rows).to_csv(csv_file, index=False, encoding="utf-8")
print(f"📄 CSV saved as {csv_file}")
