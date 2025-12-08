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
sku_file = "Schneider_sku.xlsx"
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
completed_skus = set()

# Load first JSON
if os.path.exists(json_file):
    try:
        with open(json_file, "r", encoding="utf-8") as f:
            old = json.load(f)
        completed_skus.update(r.get("sku") for r in old if "sku" in r)
        results.extend(old)
        print(f"Loaded {len(old)} results from {json_file}.")
    except:
        print("❗ Could not load first JSON (may be corrupted).")

# Load second JSON
if os.path.exists(json_file_2):
    try:
        with open(json_file_2, "r", encoding="utf-8") as f:
            old = json.load(f)
        completed_skus.update(r.get("sku") for r in old if "sku" in r)
        results.extend(old)
        print(f"Loaded {len(old)} results from {json_file_2}.")
    except:
        print("❗ Could not load second JSON (may be corrupted).")

# Remove duplicates if both JSON files had same SKUs
results_dict = {r["sku"]: r for r in results if "sku" in r}
results = list(results_dict.values())

# --------------------------
# Selenium setup
# --------------------------
options = webdriver.ChromeOptions()
# options.add_argument("--headless")  # Uncomment to run headless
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
# SCRAPE BULLET POINTS
# --------------------------
def get_documents_from_pes_asset_bar(driver):
    """Extract bullet points from Schneider shadow DOM."""
    data = {
        "sku": "",
        "url": driver.current_url,
        "features": []
    }

    try:
        outer_host = WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.TAG_NAME, "pes-app-spryker-pdp"))
        )

        # Level 1
        shadow_root = driver.execute_script("return arguments[0].shadowRoot", outer_host)

        # Level 2
        outer_host = driver.execute_script(
            "return arguments[0].querySelector('pes-main-area')", shadow_root)
        shadow_root = driver.execute_script("return arguments[0].shadowRoot", outer_host)

        # Level 3
        outer_host = driver.execute_script(
            "return arguments[0].querySelector('pes-bullet-points')", shadow_root)
        shadow_root = driver.execute_script("return arguments[0].shadowRoot", outer_host)

        # Correct bullet selector
        bullets = shadow_root.find_elements(By.CLASS_NAME, "bullet-item__label")

        for idx, bullet in enumerate(bullets, 1):
            text = bullet.text.strip()
            if text:
                print(f"Found bullet point: {text}")
                data[f"features_{idx}"] = text

    except TimeoutException:
        print("❗ Bullet section not found on this page.")

    except Exception as e:
        print(f"❗ Bullet extraction error: {e}")

    return data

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

    # Extract bullet points
    data = get_documents_from_pes_asset_bar(driver)
    data["sku"] = sku_clean

    results.append(data)
    completed_skus.add(sku_clean)

    # Save JSON after every SKU
    save_progress()
    print(f"💾 Saved progress for SKU {sku_clean} ({index}/{len(skus)})")

# Final save
save_progress()
print("\n✅ DONE — All SKUs processed.")

# --------------------------
# BUILD CSV: Features as Columns
# --------------------------
rows = []

for r in results:
    sku = r["sku"]
    url = r["url"]
    row = {
        "sku": sku,
        "product_url": url
    }
    for idx, feature in enumerate(r.get("features", []), start=1):
        row[f"feature_{idx}"] = feature
    rows.append(row)

# Ensure all rows have same columns
df = pd.DataFrame(rows)
df.to_csv(csv_file, index=False, encoding="utf-8")
print(f"📄 CSV saved as {csv_file}")
