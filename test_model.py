import joblib
import pandas as pd
import re
from difflib import get_close_matches


bundle = joblib.load("real_estate_final_model.pkl")
model = bundle["model"]
location_rate_map = bundle["location_rate_map"]
global_price_per_sqft = bundle["global_price_per_sqft"]

final_estimator = model.named_steps["model"] if hasattr(model, "named_steps") else model


def simplify_location_text(value):
    return " ".join(str(value).strip().lower().split())


def compact_location_text(value):
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def remove_mumbai_suffix(value):
    text = simplify_location_text(value)
    for suffix in [" mumbai", ", mumbai", " mum", ", mum"]:
        if text.endswith(suffix):
            return text[: -len(suffix)].strip()
    return text


locations = sorted(bundle.get("locations", location_rate_map.keys()))
location_lookup = {simplify_location_text(location): location for location in locations}
compact_location_lookup = {compact_location_text(location): location for location in locations}
simplified_location_keys = list(location_lookup.keys())
compact_location_keys = list(compact_location_lookup.keys())

location_aliases = {
    "lalbaug": "Lal Baug",
    "lalbag": "Lal Baug",
    "lalbagh": "Lal Baug",
    "lowerparel": "Lower Parel",
    "lowerparelwest": "Lower Parel West",
    "andheriwest": "Andheri West",
    "andherieast": "Andheri East",
    "bandrawest": "Bandra West",
    "bandraeast": "Bandra East",
    "borivaliwest": "Borivali West",
    "borivalieast": "Borivali East",
    "maladwest": "Malad West",
    "maladeast": "Malad East",
    "goregaonwest": "Goregaon West",
    "goregaoneast": "Goregaon East",
    "mulundwest": "Mulund West",
    "mulundeast": "Mulund East",
    "vileparlewest": "Vile Parle West",
    "vileparleeast": "Vile Parle East",
    "santacruzwest": "Santacruz West",
    "santacruzeast": "Santacruz East",
    "ghatkoparwest": "Ghatkopar West",
    "ghatkopareast": "Ghatkopar East",
    "nalasoparawest": "Nalasopara West",
    "nalasoparaeast": "Nalasopara East",
    "nallasoparawest": "Nalasopara West",
    "nallasoparaeast": "Nalasopara East",
    "miraroad": "Mira Road",
    "kandivaliwest": "Kandivali West",
    "kandivalieast": "Kandivali East",
}

location_aliases = {
    alias: canonical
    for alias, canonical in location_aliases.items()
    if canonical in locations
}


def normalize_location(user_location, cutoff=0.85):
    no_city = remove_mumbai_suffix(user_location)
    simplified = simplify_location_text(no_city)
    compact = compact_location_text(no_city)

    if simplified in location_lookup:
        return location_lookup[simplified]

    if compact in location_aliases:
        return location_aliases[compact]

    if compact in compact_location_lookup:
        return compact_location_lookup[compact]

    compact_matches = get_close_matches(compact, compact_location_keys, n=1, cutoff=cutoff)
    if compact_matches:
        return compact_location_lookup[compact_matches[0]]

    matches = get_close_matches(simplified, simplified_location_keys, n=1, cutoff=cutoff)
    if matches:
        return location_lookup[matches[0]]

    return str(user_location).strip()


def predict_price(area, location, bhk_type, furnishing, bathroom):
    normalized_location = normalize_location(location)

    test_property = pd.DataFrame(
        [
            {
                "area": area,
                "location": normalized_location,
                "bhk_type": bhk_type,
                "furnishing": furnishing,
                "bathroom": bathroom,
            }
        ]
    )

    test_property["location_avg_price_per_sqft"] = (
        test_property["location"].map(location_rate_map).fillna(global_price_per_sqft)
    )

    predicted_price = model.predict(test_property)[0]

    print("MODEL TEST OUTPUT")
    print("-----------------")
    print(f"Final estimator type: {type(final_estimator).__name__}")
    print(f"Input location: {location}")
    print(f"Normalized location: {normalized_location}")
    print(f"Area: {area} sqft")
    print(f"BHK: {bhk_type}")
    print(f"Furnishing: {furnishing}")
    print(f"Bathroom: {bathroom}")
    print(f"Predicted price: Rs {predicted_price:,.0f}")
    print(f"Predicted price in Cr: Rs {predicted_price / 10_000_000:.2f} Cr")


if __name__ == "__main__":
    predict_price(
        area=750,
        location="parabhadevi",
        bhk_type="1 BHK",
        furnishing="Semi-Furnished",
        bathroom=2,
    )
