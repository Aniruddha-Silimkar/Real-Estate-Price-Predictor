import re
import time
from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse

import pandas as pd
from selenium import webdriver
from selenium.common.exceptions import InvalidSessionIdException, TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


OUTPUT_FILE = "mumbai_properties.csv"
TARGET_LISTINGS = 3000
MAX_PAGES_PER_SEARCH = 50

SEARCHES = [
    {
        "name": "studio_or_1rk",
        "url": "https://www.magicbricks.com/studio-apartment-for-sale-in-mumbai-pppfs",
    },
    {
        "name": "1_bhk",
        "url": "https://www.magicbricks.com/1-bhk-flats-in-mumbai-for-sale-pppfs",
    },
    {
        "name": "2_bhk",
        "url": "https://www.magicbricks.com/2-bhk-flats-in-mumbai-for-sale-pppfs",
    },
    {
        "name": "3_bhk",
        "url": "https://www.magicbricks.com/3-bhk-flats-in-mumbai-for-sale-pppfs",
    },
    {
        "name": "4_bhk",
        "url": "https://www.magicbricks.com/4-bhk-flats-in-mumbai-for-sale-pppfs",
    },
    {
        "name": "5_bhk",
        "url": "https://www.magicbricks.com/5-bhk-flats-in-mumbai-for-sale-pppfs",
    },
    {
        "name": "all_flats",
        "url": "https://www.magicbricks.com/flats-in-mumbai-for-sale-pppfs",
    },
    {
        "name": "all_mumbai",
        "url": "https://www.magicbricks.com/property-for-sale/residential-real-estate?cityName=Mumbai",
    },
]

COLUMNS = [
    "search_type",
    "bhk_type",
    "title",
    "price",
    "area",
    "locality",
    "location",
    "status",
    "transaction",
    "furnishing",
    "society",
    "bathroom",
    "balcony",
    "description",
    "property_url",
    "page_url",
]


def clean_text(text):
    if pd.isna(text):
        return ""
    return " ".join(str(text).split())


def page_url(base_url, page):
    if page == 1:
        return base_url

    parsed = urlparse(base_url)
    if parsed.query:
        separator = "&" if "?" in base_url else "?"
        return f"{base_url}{separator}page={page}"

    return f"{base_url}/page-{page}"


def get_location_from_title(title):
    title = clean_text(title)
    markers = [" for Sale in ", " for sale in "]
    for marker in markers:
        if marker in title:
            return title.split(marker, 1)[1].strip()
    return title or "N/A"


def get_locality(location):
    location = clean_text(location)
    if not location or location == "N/A":
        return "N/A"

    parts = [part.strip() for part in location.split(",") if part.strip()]
    if len(parts) >= 2 and parts[-1].lower() == "mumbai":
        return parts[-2]
    if parts:
        return parts[-1].replace(" Mumbai", "").strip()
    return location.replace(" Mumbai", "").strip()


def get_bhk_type(title):
    title = clean_text(title)
    match = re.search(r"\b\d+\s*BHK\b", title, flags=re.IGNORECASE)
    if match:
        return match.group(0).upper().replace(" ", " ")
    if "studio apartment" in title.lower():
        return "Studio/1 RK"
    if "1 rk" in title.lower():
        return "1 RK"
    return "N/A"


def scrape_visible_cards(driver, search_name):
    return driver.execute_script(
        """
        const clean = (value) => (value || '').replace(/\\s+/g, ' ').trim();

        return Array.from(document.querySelectorAll('.mb-srp__card')).map((card) => {
            const titleEl = card.querySelector('.mb-srp__card--title');
            const priceEl = card.querySelector('.mb-srp__card__price--amount');
            const linkEl = card.querySelector('.view-property-link');
            const descEl = card.querySelector('.mb-srp__card--desc--text');
            const summaryItems = Array.from(card.querySelectorAll('.mb-srp__card__summary__list--item'));
            const summary = {};

            summaryItems.forEach((item) => {
                const label = clean(item.querySelector('.mb-srp__card__summary--label')?.textContent).toLowerCase();
                const value = clean(item.querySelector('.mb-srp__card__summary--value')?.textContent);
                if (label && value) summary[label] = value;
            });

            const area = summary['carpet area'] || summary['super area'] || summary['plot area'] || '';

            return {
                search_type: arguments[0],
                title: clean(titleEl?.textContent),
                price: clean(priceEl?.textContent),
                area: area,
                status: summary['status'] || '',
                transaction: summary['transaction'] || '',
                furnishing: summary['furnishing'] || '',
                society: summary['society'] || '',
                bathroom: summary['bathroom'] || '',
                balcony: summary['balcony'] || '',
                description: clean(descEl?.textContent),
                property_url: linkEl?.href || ''
            };
        });
        """,
        search_name,
    )


def save_rows(rows, output_file):
    df = pd.DataFrame(rows)
    df = df.reindex(columns=COLUMNS)

    try:
        df.to_csv(output_file, index=False, encoding="utf-8-sig")
        return output_file
    except PermissionError:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        fallback_file = f"mumbai_properties_{timestamp}.csv"
        df.to_csv(fallback_file, index=False, encoding="utf-8-sig")
        print(f"{output_file} is open or locked, so saved to {fallback_file} instead.")
        return fallback_file


def make_driver():
    driver_options = Options()
    driver_options.add_argument("--start-maximized")
    driver_options.add_argument("--disable-blink-features=AutomationControlled")
    driver_options.add_argument("--disable-dev-shm-usage")
    driver_options.add_argument("--no-sandbox")
    driver = webdriver.Chrome(options=driver_options)
    driver.set_page_load_timeout(60)
    driver.set_script_timeout(60)
    return driver


def load_existing_rows(output_file):
    if not Path(output_file).exists():
        return [], set()

    df = pd.read_csv(output_file)
    df = df.reindex(columns=COLUMNS)
    existing_rows = df.to_dict("records")
    existing_keys = {
        clean_text(row.get("property_url")) or clean_text(row.get("title"))
        for row in existing_rows
        if clean_text(row.get("property_url")) or clean_text(row.get("title"))
    }
    return existing_rows, existing_keys


options = Options()
options.add_argument("--start-maximized")
options.add_argument("--disable-blink-features=AutomationControlled")

rows, seen_keys = load_existing_rows(OUTPUT_FILE)
saved_file = OUTPUT_FILE

if rows:
    print(f"Loaded {len(rows)} existing listings from {OUTPUT_FILE}")

for search in SEARCHES:
    if len(rows) >= TARGET_LISTINGS:
        break

    driver = make_driver()
    wait = WebDriverWait(driver, 20)

    try:
        for page in range(1, MAX_PAGES_PER_SEARCH + 1):
            if len(rows) >= TARGET_LISTINGS:
                break

            url = page_url(search["url"], page)
            print(f"Opening {search['name']} page {page}: {url}")

            for attempt in range(1, 3):
                try:
                    driver.get(url)
                    break
                except Exception as exc:
                    print(f"Page load failed on attempt {attempt}: {exc.__class__.__name__}")
                    try:
                        driver.quit()
                    except Exception:
                        pass
                    driver = make_driver()
                    wait = WebDriverWait(driver, 20)
            else:
                print(f"Skipping {search['name']} page {page} after repeated load failures")
                continue

            try:
                wait.until(EC.presence_of_all_elements_located((By.CLASS_NAME, "mb-srp__card")))
            except TimeoutException:
                print(f"No listings loaded for {search['name']} page {page}")
                continue

            cards = scrape_visible_cards(driver, search["name"])
            added = 0
            current_page_url = driver.current_url

            for card in cards:
                title = clean_text(card.get("title"))
                property_url = clean_text(card.get("property_url"))
                key = property_url or title

                if not title or key in seen_keys:
                    continue

                location = get_location_from_title(title)
                card["title"] = title
                card["price"] = clean_text(card.get("price")) or "N/A"
                card["area"] = clean_text(card.get("area")) or "N/A"
                card["location"] = location
                card["locality"] = get_locality(location)
                card["bhk_type"] = get_bhk_type(title)
                card["page_url"] = current_page_url

                rows.append(card)
                seen_keys.add(key)
                added += 1

                if len(rows) >= TARGET_LISTINGS:
                    break

            print(f"Added {added} listings. Total unique listings: {len(rows)}")
            saved_file = save_rows(rows, OUTPUT_FILE)
            time.sleep(1.5)

    except Exception as exc:
        print(f"Browser stopped during {search['name']}: {exc.__class__.__name__}")
        saved_file = save_rows(rows, OUTPUT_FILE)

    finally:
        try:
            driver.quit()
        except WebDriverException:
            pass

saved_file = save_rows(rows, OUTPUT_FILE)
df = pd.DataFrame(rows).reindex(columns=COLUMNS)
print(f"Saved {len(df)} unique listings to {saved_file}")
print(df["bhk_type"].value_counts(dropna=False).to_string())
