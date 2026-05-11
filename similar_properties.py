import re

import pandas as pd


def parse_price(value):
    text = str(value).replace(",", "").strip().lower()
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)", text)
    if not match:
        return None

    number = float(match.group(1))
    if "cr" in text or "crore" in text:
        return number * 10_000_000
    if "lac" in text or "lakh" in text:
        return number * 100_000
    return number


def parse_area(value):
    text = str(value).replace(",", "").strip().lower()
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)", text)
    if not match:
        return None

    area = float(match.group(1))
    if area <= 0:
        return None
    if "sqm" in text or "sq m" in text:
        return area * 10.7639
    return area


def load_property_records(csv_path):
    records = pd.read_csv(csv_path)
    records["price_num"] = records["price"].map(parse_price)
    records["area_num"] = records["area"].map(parse_area)
    return records[
        records["price_num"].notna()
        & records["area_num"].notna()
        & records["location"].notna()
    ].copy()


def simplify_text(value):
    return " ".join(str(value).strip().lower().split())


def find_similar_properties(
    *,
    records,
    area,
    location,
    bhk_type,
    furnishing,
    bathroom,
    limit=5,
):
    target_area = float(area)
    target_bathroom = float(bathroom)
    target_location = simplify_text(location)
    target_bhk = simplify_text(bhk_type)
    target_furnishing = simplify_text(furnishing)

    scored = records.copy()
    scored["location_text"] = scored["location"].map(simplify_text)
    scored["locality_text"] = scored["locality"].map(simplify_text)
    scored["bhk_text"] = scored["bhk_type"].map(simplify_text)
    scored["furnishing_text"] = scored["furnishing"].map(simplify_text)
    scored["bathroom_num"] = pd.to_numeric(scored["bathroom"], errors="coerce")

    location_match = (
        scored["location_text"].eq(target_location)
        | scored["locality_text"].eq(target_location)
        | scored["location_text"].str.contains(target_location, regex=False, na=False)
        | scored["locality_text"].str.contains(target_location, regex=False, na=False)
    )
    scored = scored[location_match].copy()
    if scored.empty:
        return []

    area_difference = (scored["area_num"] - target_area).abs()
    scored["similarity_score"] = (
        area_difference / max(target_area, 1)
        + scored["bhk_text"].ne(target_bhk).astype(int) * 0.75
        + scored["furnishing_text"].ne(target_furnishing).astype(int) * 0.2
        + (scored["bathroom_num"].fillna(target_bathroom) - target_bathroom).abs() * 0.2
    )

    sorted_records = scored.sort_values(
        ["similarity_score", "price_num", "area_num"],
        ascending=[True, True, True],
    )

    results = []
    seen_listings = set()
    for _, row in sorted_records.iterrows():
        listing_key = (
            simplify_text(row.get("title")),
            simplify_text(row.get("location")),
            round(float(row["price_num"])),
            round(float(row["area_num"])),
        )
        if listing_key in seen_listings:
            continue

        seen_listings.add(listing_key)
        price = float(row["price_num"])
        area_value = float(row["area_num"])
        property_url = row.get("property_url")
        if pd.isna(property_url):
            property_url = ""

        results.append(
            {
                "title": str(row.get("title") or "Property listing"),
                "location": str(row.get("location") or row.get("locality") or ""),
                "locality": str(row.get("locality") or ""),
                "bhk_type": str(row.get("bhk_type") or ""),
                "price": str(row.get("price") or ""),
                "price_num": round(price),
                "price_cr": round(price / 10_000_000, 2),
                "area": str(row.get("area") or ""),
                "area_num": round(area_value),
                "price_per_sqft": round(price / area_value),
                "furnishing": str(row.get("furnishing") or "Unknown"),
                "bathroom": None if pd.isna(row.get("bathroom")) else float(row.get("bathroom")),
                "society": str(row.get("society") or ""),
                "property_url": str(property_url),
            }
        )

        if len(results) >= limit:
            break

    return results
