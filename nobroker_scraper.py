import re
import shutil
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


OUTPUT_FILE = "mumbai_properties.csv"
TARGET_TOTAL_ROWS = 2000
MAX_ROWS_PER_LOCALITY = 35
SCROLL_ROUNDS = 6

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

LOCALITY_SLUGS = [
    "andheri_west",
    "andheri_east",
    "bandra_west",
    "bandra_east",
    "borivali_west",
    "borivali_east",
    "kandivali_west",
    "kandivali_east",
    "malad_west",
    "malad_east",
    "goregaon_west",
    "goregaon_east",
    "jogeshwari_west",
    "jogeshwari_east",
    "vile_parle_west",
    "vile_parle_east",
    "santacruz_west",
    "santacruz_east",
    "khar_west",
    "juhu",
    "versova",
    "powai",
    "chandivali",
    "kurla",
    "ghatkopar_west",
    "ghatkopar_east",
    "vikhroli",
    "bhandup_west",
    "mulund_west",
    "mulund_east",
    "chembur",
    "sion",
    "dadar_west",
    "dadar_east",
    "mahim",
    "matunga",
    "parel",
    "lower_parel",
    "worli",
    "prabhadevi",
    "byculla",
    "mazgaon",
    "girgaon",
    "colaba",
    "cuffe_parade",
    "mira_road",
    "thane_west",
    "navi_mumbai",
    "kharghar",
    "panvel",
]


def clean_text(value):
    if pd.isna(value):
        return ""
    return " ".join(str(value).split())


def title_case_slug(slug):
    return " ".join(part.capitalize() for part in slug.split("_"))


def dedupe_key(row):
    url = clean_text(row.get("property_url")).lower()
    if url:
        return f"url::{url}"
    parts = [
        clean_text(row.get("title")).lower(),
        clean_text(row.get("price")).lower(),
        clean_text(row.get("area")).lower(),
        clean_text(row.get("locality")).lower(),
    ]
    return "core::" + "|".join(parts)


def get_bhk_type(title):
    title = clean_text(title)
    match = re.search(r"\b(\d+)\s*BHK\b", title, flags=re.IGNORECASE)
    if match:
        return f"{match.group(1)} BHK"
    if re.search(r"\b1\s*RK\b", title, flags=re.IGNORECASE):
        return "1 RK"
    return "N/A"


def get_society(title):
    match = re.search(r"\bIn\s+(.+?)\s+For Sale\b", title, flags=re.IGNORECASE)
    return clean_text(match.group(1)) if match else ""


def make_driver():
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--no-sandbox")
    options.add_argument("--window-size=1366,1800")
    driver = webdriver.Chrome(options=options)
    driver.set_page_load_timeout(60)
    driver.set_script_timeout(60)
    return driver


def locality_url(slug):
    return f"https://www.nobroker.in/flats-for-sale-in-{slug}_mumbai"


def parse_card(card, locality, page_url):
    raw_text = str(card.get("text") or "")
    lines = [clean_text(line) for line in raw_text.splitlines() if clean_text(line)]
    text = clean_text(raw_text)
    if len(lines) < 4:
        return None

    title = next((line for line in lines if " For Sale" in line), "")
    price = next(
        (
            line
            for line in lines
            if "/sq.ft" not in line.lower()
            and "per sq.ft" not in line.lower()
            and re.search(r"^(₹|\?)?\s*[\d,.]+\s*(Lac|Lacs|Cr|Crore|Crores)\b", line, re.I)
        ),
        "",
    )
    area = next((line for line in lines if re.search(r"\b\d[\d,]*\s*sqft\b", line, re.I)), "")
    furnishing = next((line for line in lines if line in {"Unfurnished", "Semi Furnished", "Semi-Furnished", "Fully Furnished", "Furnished"}), "")

    if not title or not price or not area:
        return None
    if price.startswith("?"):
        price = "₹" + price[1:]

    title_index = lines.index(title)
    society = get_society(title)
    location = ""
    for line in lines[title_index + 1 :]:
        if line.startswith("₹") or line.startswith("?") or line == "Nearby":
            continue
        if "sqft" in line.lower() or line in {"East", "West", "North", "South"}:
            continue
        if line == society:
            continue
        if line not in {"Add notes", "Contact Owner", "Get Owner Details", "EXCLUSIVE DEAL", "Explore Nearby", "Not under loan"}:
            location = line
            break

    bathroom = ""
    for index, line in enumerate(lines[:-1]):
        if lines[index + 1] == "Bathrooms" and re.fullmatch(r"\d+", line):
            bathroom = line
            break

    return {
        "search_type": "nobroker_" + locality.lower().replace(" ", "_"),
        "bhk_type": get_bhk_type(title),
        "title": title,
        "price": price,
        "area": area.replace(",", ""),
        "locality": locality,
        "location": location or locality,
        "status": "",
        "transaction": "Resale",
        "furnishing": furnishing.replace("Fully Furnished", "Furnished").replace("Semi Furnished", "Semi-Furnished"),
        "society": society,
        "bathroom": bathroom,
        "balcony": "",
        "description": text,
        "property_url": card.get("href") or "",
        "page_url": page_url,
    }


def scrape_locality(driver, slug):
    url = locality_url(slug)
    locality = title_case_slug(slug)
    driver.get(url)

    try:
        WebDriverWait(driver, 18).until(EC.presence_of_element_located((By.CSS_SELECTOR, "article[id^='article_']")))
    except TimeoutException:
        return []

    previous_count = 0
    for _ in range(SCROLL_ROUNDS):
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(1.8)
        count = len(driver.find_elements(By.CSS_SELECTOR, "article[id^='article_']"))
        if count == previous_count:
            break
        previous_count = count

    cards = driver.execute_script(
        """
        return Array.from(document.querySelectorAll("article[id^='article_']")).map((article) => {
            const link = article.querySelector("a[href]");
            const propertyNode = Array.from(article.querySelectorAll("[id]")).find((node) => node.id && node.id !== article.id);
            const fallbackId = propertyNode ? `${location.href}#${propertyNode.id}` : "";
            return {
                text: article.innerText || "",
                href: link ? new URL(link.getAttribute("href"), location.origin).href : fallbackId
            };
        });
        """
    )

    rows = []
    for card in cards:
        row = parse_card(card, locality, driver.current_url)
        if row:
            rows.append(row)
        if len(rows) >= MAX_ROWS_PER_LOCALITY:
            break
    return rows


def load_existing():
    if not Path(OUTPUT_FILE).exists():
        return pd.DataFrame(columns=COLUMNS), set()
    df = pd.read_csv(OUTPUT_FILE, encoding="utf-8-sig").reindex(columns=COLUMNS)
    df = df.fillna("")
    seen = set()
    keep = []
    for _, row in df.iterrows():
        key = dedupe_key(row)
        if key in seen:
            keep.append(False)
        else:
            seen.add(key)
            keep.append(True)
    return df.loc[keep].copy(), seen


def save_dataset(df):
    backup = Path(f"mumbai_properties_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")
    if Path(OUTPUT_FILE).exists():
        shutil.copy2(OUTPUT_FILE, backup)
        print(f"Backup saved: {backup}")
    df.reindex(columns=COLUMNS).to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")


def main():
    df, seen = load_existing()
    print(f"Starting with {len(df)} de-duplicated rows")

    driver = make_driver()
    added_rows = []
    try:
        for slug in LOCALITY_SLUGS:
            if len(df) + len(added_rows) >= TARGET_TOTAL_ROWS:
                break
            try:
                rows = scrape_locality(driver, slug)
            except WebDriverException as exc:
                print(f"{slug}: restarting browser after {exc.__class__.__name__}")
                try:
                    driver.quit()
                except WebDriverException:
                    pass
                driver = make_driver()
                try:
                    rows = scrape_locality(driver, slug)
                except WebDriverException as retry_exc:
                    print(f"{slug}: skipped after retry error {retry_exc.__class__.__name__}")
                    continue

            added = 0
            for row in rows:
                key = dedupe_key(row)
                if key in seen:
                    continue
                seen.add(key)
                added_rows.append(row)
                added += 1
                if len(df) + len(added_rows) >= TARGET_TOTAL_ROWS:
                    break

            print(f"{slug}: scraped {len(rows)}, added {added}, total pending {len(df) + len(added_rows)}")
            time.sleep(1.2)
    finally:
        driver.quit()

    if added_rows:
        combined = pd.concat([df, pd.DataFrame(added_rows)], ignore_index=True).reindex(columns=COLUMNS)
    else:
        combined = df.reindex(columns=COLUMNS)

    save_dataset(combined)
    print(f"Saved {len(combined)} rows to {OUTPUT_FILE}; added {len(added_rows)} new NoBroker rows")


if __name__ == "__main__":
    main()
