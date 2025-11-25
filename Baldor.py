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
from bs4 import BeautifulSoup
# --------------------------
# Config
# --------------------------
sku_file = "Baldor_sku.xlsx"
json_file = "Baldor.json"
csv_file = "Baldor.csv"
backup_every = 10  # backup JSON every N SKUs
base_url = "https://www.nvent.com"
MAX_RETRIES = 3
PAGE_LOAD_TIMEOUT = 30

# --------------------------
# Load SKU list
# --------------------------
df_skus = pd.read_excel(sku_file)
skus = df_skus['SKU'].astype(str).tolist()

# --------------------------
# Load existing progress
# --------------------------
results = []
completed_skus = set()

if os.path.exists(json_file):
    try:
        with open(json_file, "r", encoding="utf-8") as f:
            results = json.load(f)
        completed_skus = {r.get("sku") for r in results if "sku" in r}
        print(f"Loaded {len(completed_skus)} completed SKUs from {json_file}.")
    except json.JSONDecodeError:
        print(f"⚠️ Warning: {json_file} is corrupted or incomplete. Starting fresh backup.")
        shutil.copy(json_file, json_file + ".corrupt_backup")
        results = []
        completed_skus = set()

# --------------------------
# Setup Selenium
# --------------------------
options = webdriver.ChromeOptions()
# options.add_argument("--headless")
options.add_argument("--disable-gpu")
options.add_argument("--window-size=1920,1080")
driver = webdriver.Chrome(options=options)

# --------------------------
# Helper functions
# --------------------------
def sanitize_filename(name):
    return re.sub(r'[\\/*?:"<>|]', "_", name)

def save_progress():
    """Save results safely with atomic write."""
    tmp_file = json_file + ".tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=4)
    os.replace(tmp_file, json_file)

def safe_get(url, retries=MAX_RETRIES):
    """Safely load a page with retries and driver restart if frozen."""
    global driver
    for attempt in range(1, retries + 1):
        try:
            driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT)
            driver.get(url)
            return True
        except TimeoutException:
            print(f"⏱️ Timeout loading {url} (attempt {attempt}/{retries})")
            try:
                driver.execute_script("window.stop();")
            except:
                pass
        except WebDriverException as e:
            print(f"⚠️ WebDriver error: {e}. Restarting driver...")
            try:
                driver.quit()
            except:
                pass
            driver = webdriver.Chrome(options=options)
        time.sleep(2)
    print(f"❌ Failed to load {url} after {retries} attempts.")
    return False

# --------------------------
# Scrape loop
# --------------------------
for index, sku in enumerate(skus, start=1):
    # sku ="ps1spe21812w"
    sku_clean = sku.replace("Baldor ", "")
    if ".0" in sku:
        # add four decimal places if excel converted to float
        try:
            sku_clean = f"{float(sku_clean):.4f}"
        except:
            pass
    

    if sku_clean in completed_skus:
        print(f"[{index}/{len(skus)}] SKU {sku_clean} already scraped. Skipping.")
        continue

    print(f"[{index}/{len(skus)}] Searching for SKU: {sku_clean}")
    search_url = f"https://www.baldor.com/catalog/{sku_clean}#tab=%22drawings%22"

    if not safe_get(search_url):
        print(f"Skipping {sku_clean} due to repeated timeouts.")
        continue

    # Wait for hits
  
    data = { }
    data["sku"] = sku_clean
    data["url"] = search_url
    try:
        hits_div = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CLASS_NAME, "section.drawings"))
        )
    except:
        print(f"No hits found for {sku_clean}")
        pass
    try:
        page_source = driver.page_source
        
        soup = BeautifulSoup(page_source, "html.parser")
        drawing_sections = soup.select("div.section.drawings div[ng-repeat]")

        for section in drawing_sections:
            # Drawing name (e.g., "Dimension Sheet")
            name_tag = section.find("h3")
            if not name_tag:
                continue
            
            drawing_name = name_tag.get_text(strip=True)

            # Iterate each <a> inside the group
            for a_tag in section.find_all("a", href=True):
                link = a_tag["href"]                    # PDF/drawing link
                img = a_tag.find("img")                 # image tag
                img_src = img["src"] if img else None   # preview image URL

                data[f"{drawing_name} Link"] = base_url + link
                data[f"{drawing_name} Image"] = img_src

        # data["Image"] = hits_div.find_element(By.TAG_NAME, "img").get_attribute("src")
    except:
        pass
    
    # Features
    features_data = {}
    

    data.update(features_data)
    results.append(data)
    completed_skus.add(sku_clean)

    # Save JSON incrementally
    save_progress()
    print(f"✅ Saved SKU {sku_clean} to JSON.")

    # Periodic backup
    if index % backup_every == 0:
        shutil.copy(json_file, json_file + ".bak")
        print("💾 Backup created.")

    time.sleep(1.5)  # polite delay

# --------------------------
# Save CSV at end
# --------------------------
df_results = pd.DataFrame(results)
df_results.to_csv(csv_file, index=False, encoding="utf-8")
print("🎉 Scraping complete! JSON and CSV files saved.")

driver.quit()
