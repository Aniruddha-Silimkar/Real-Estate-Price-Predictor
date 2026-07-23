import csv
import os
import re
from difflib import get_close_matches
from pathlib import Path

import joblib
import pandas as pd
from flask import Flask, jsonify, render_template, request, send_file

from budget_finder import find_budget_locations_batch
from data_quality_adjustments import (
    MANUAL_LOCATION_RATE_OVERRIDES,
    PREDICTION_LOCATION_FALLBACKS,
)
from location_comparison import compare_locations
from similar_properties import find_similar_properties, load_property_records


BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "real_estate_final_model.pkl"
MAP_IMAGE_PATH = BASE_DIR / "sample_mumbai_location_coverage_osm.png"
GEOCODES_PATH = BASE_DIR / "sample_mumbai_location_geocodes.csv"
PROPERTIES_PATH = BASE_DIR / "mumbai_properties.csv"

PRICE_NOTE = (
    "Prediction note: same area with different BHK types may not always increase "
    "price because property layout, carpet/super-built-up area, and listing quality vary."
)

app = Flask(__name__)
FRONTEND_ORIGIN = os.environ.get("FRONTEND_ORIGIN", "*").rstrip("/")

bundle = joblib.load(MODEL_PATH)
model = bundle["model"]
location_rate_map = dict(bundle["location_rate_map"])
location_rate_map.update(MANUAL_LOCATION_RATE_OVERRIDES)
global_price_per_sqft = bundle["global_price_per_sqft"]
location_outlier_replacements = {
    "upperworli": "Worli",
}
outlier_locations = {"Upper Worli"}
locations = sorted(
    location
    for location in bundle.get("locations", location_rate_map.keys())
    if location not in outlier_locations
)
final_estimator = model.named_steps["model"] if hasattr(model, "named_steps") else model
property_records = load_property_records(PROPERTIES_PATH)


@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = FRONTEND_ORIGIN
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response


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


location_lookup = {simplify_location_text(location): location for location in locations}
compact_location_lookup = {compact_location_text(location): location for location in locations}
simplified_location_keys = list(location_lookup.keys())
compact_location_keys = list(compact_location_lookup.keys())

location_aliases = {
    **location_outlier_replacements,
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

    if not simplified:
        return "", []

    if simplified in location_lookup:
        return location_lookup[simplified], []

    if compact in location_aliases:
        return location_aliases[compact], []

    if compact in compact_location_lookup:
        return compact_location_lookup[compact], []

    compact_matches = get_close_matches(compact, compact_location_keys, n=5, cutoff=cutoff)
    if compact_matches:
        suggestions = [compact_location_lookup[match] for match in compact_matches]
        return suggestions[0], suggestions

    matches = get_close_matches(simplified, simplified_location_keys, n=5, cutoff=cutoff)
    suggestions = [location_lookup[match] for match in matches]
    if suggestions:
        return suggestions[0], suggestions

    return str(user_location).strip(), []


def get_location_suggestions(query, limit=10, cutoff=0.55):
    normalized_query = simplify_location_text(query)
    compact_query = compact_location_text(query)

    if not normalized_query:
        return locations[:limit]

    starts_with = [
        location
        for location in locations
        if simplify_location_text(location).startswith(normalized_query)
        or compact_location_text(location).startswith(compact_query)
    ]
    contains = [
        location
        for location in locations
        if normalized_query in simplify_location_text(location)
        or compact_query in compact_location_text(location)
    ]
    direct_suggestions = list(dict.fromkeys(starts_with + contains))
    if direct_suggestions:
        return direct_suggestions[:limit]

    fuzzy = get_close_matches(normalized_query, simplified_location_keys, n=limit, cutoff=cutoff)
    fuzzy_locations = [location_lookup[match] for match in fuzzy]

    return list(dict.fromkeys(fuzzy_locations))[:limit]


def resolve_selected_location(user_location):
    no_city = remove_mumbai_suffix(user_location)
    simplified = simplify_location_text(no_city)
    compact = compact_location_text(no_city)

    if not simplified:
        return "", []

    if simplified in location_lookup:
        return location_lookup[simplified], []

    if compact in location_aliases:
        return location_aliases[compact], []

    if compact in compact_location_lookup:
        return compact_location_lookup[compact], []

    return "", get_location_suggestions(user_location, limit=5)


def parse_positive_float(data, field_name):
    value = data.get(field_name)
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name} must be a number")

    if number <= 0:
        raise ValueError(f"{field_name} must be greater than 0")
    return number


def build_location_insight(location):
    location_rate = float(location_rate_map.get(location, global_price_per_sqft))
    global_rate = float(global_price_per_sqft)
    difference = location_rate - global_rate
    difference_percent = (difference / global_rate) * 100 if global_rate else 0

    if difference_percent >= 8:
        position = "above"
        summary = "This location trends above the dataset baseline."
    elif difference_percent <= -8:
        position = "below"
        summary = "This location trends below the dataset baseline."
    else:
        position = "near"
        summary = "This location is close to the dataset baseline."

    return {
        "location_price_per_sqft": round(location_rate),
        "global_price_per_sqft": round(global_rate),
        "difference_per_sqft": round(difference),
        "difference_percent": round(difference_percent, 1),
        "position": position,
        "summary": summary,
    }


# CHARTS MODULE START: dataset summary data for frontend charts.
def build_chart_data():
    bhk_summary = (
        property_records[property_records["bhk_type"].notna()]
        .groupby("bhk_type")
        .agg(median_price=("price_num", "median"), listings=("price_num", "size"))
        .reset_index()
    )
    bhk_order = {
        "Studio/1 RK": 0,
        "1 RK": 1,
        "1 BHK": 2,
        "2 BHK": 3,
        "3 BHK": 4,
        "4 BHK": 5,
        "5 BHK": 6,
    }
    bhk_summary["sort_order"] = bhk_summary["bhk_type"].map(bhk_order).fillna(99)
    bhk_summary = bhk_summary.sort_values(["sort_order", "bhk_type"])

    location_rates = [
        {
            "location": location,
            "price_per_sqft": round(float(rate)),
        }
        for location, rate in location_rate_map.items()
        if location in locations
    ]
    top_locations = sorted(
        location_rates,
        key=lambda item: item["price_per_sqft"],
        reverse=True,
    )[:10]

    return {
        "bhk_median_price": [
            {
                "bhk_type": row["bhk_type"],
                "median_price": round(float(row["median_price"])),
                "median_price_cr": round(float(row["median_price"]) / 10_000_000, 2),
                "listings": int(row["listings"]),
            }
            for _, row in bhk_summary.iterrows()
        ],
        "top_locations_by_rate": top_locations,
    }
# CHARTS MODULE END


def predict_price(area, location, bhk_type, furnishing, bathroom):
    normalized_location, suggestions = resolve_selected_location(location)

    if not normalized_location:
        raise ValueError("location must be selected from available dataset locations")

    model_location = PREDICTION_LOCATION_FALLBACKS.get(
        normalized_location,
        normalized_location,
    )
    test_property = pd.DataFrame(
        [
            {
                "area": area,
                "location": model_location,
                "bhk_type": str(bhk_type).strip(),
                "furnishing": str(furnishing).strip(),
                "bathroom": bathroom,
            }
        ]
    )
    test_property["location_avg_price_per_sqft"] = float(
        location_rate_map.get(normalized_location, global_price_per_sqft)
    )

    predicted_price = float(model.predict(test_property)[0])
    return predicted_price, normalized_location, suggestions


@app.get("/")
def index():
    return render_template(
        "index.html",
        model_name=type(final_estimator).__name__,
        locations_count=len(locations),
    )


@app.get("/api/status")
def health_check():
    return jsonify(
        {
            "status": "ok",
            "message": "Smart Real Estate Price Prediction API",
            "model": type(final_estimator).__name__,
            "locations_count": len(locations),
        }
    )


@app.get("/map-image")
def map_image():
    return send_file(MAP_IMAGE_PATH)


@app.get("/map-locations")
def get_map_locations():
    map_locations = []

    with GEOCODES_PATH.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        for row in reader:
            try:
                lat = float(row["lat"])
                lon = float(row["lon"])
            except (TypeError, ValueError):
                continue

            if str(row.get("in_mumbai_bounds", "")).lower() != "true":
                continue

            location = row["location"]
            if location in outlier_locations:
                continue

            map_locations.append(
                {
                    "location": location,
                    "lat": lat,
                    "lon": lon,
                    "price_per_sqft": round(float(location_rate_map.get(location, global_price_per_sqft))),
                    "display_name": row.get("display_name", ""),
                }
            )

    return jsonify({"locations": map_locations})


@app.get("/locations")
def get_locations():
    query = request.args.get("q", "").strip()
    limit = request.args.get("limit", 10)
    try:
        limit = max(1, min(int(limit), 50))
    except ValueError:
        limit = 10

    if not query:
        return jsonify({"locations": locations[:limit]})

    return jsonify({"locations": get_location_suggestions(query, limit=limit)})


# CHARTS MODULE START: frontend chart data endpoint.
@app.get("/chart-data")
def get_chart_data():
    return jsonify(build_chart_data())
# CHARTS MODULE END


@app.post("/predict")
def predict():
    data = request.get_json(silent=True) or {}

    try:
        area = parse_positive_float(data, "area")
        bathroom = parse_positive_float(data, "bathroom")
        location = str(data.get("location", "")).strip()
        bhk_type = str(data.get("bhk_type", "")).strip()
        furnishing = str(data.get("furnishing", "")).strip()

        if not location:
            raise ValueError("location is required")
        if not bhk_type:
            raise ValueError("bhk_type is required")
        if not furnishing:
            raise ValueError("furnishing is required")

        normalized_location, suggestions = resolve_selected_location(location)
        if not normalized_location:
            return jsonify(
                {
                    "error": "location must be selected from available dataset locations",
                    "requires_location_selection": True,
                    "location_suggestions": suggestions,
                }
            ), 400

        predicted_price, normalized_location, suggestions = predict_price(
            area=area,
            location=normalized_location,
            bhk_type=bhk_type,
            furnishing=furnishing,
            bathroom=bathroom,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(
        {
            "input": {
                "area": area,
                "location": location,
                "bhk_type": bhk_type,
                "furnishing": furnishing,
                "bathroom": bathroom,
            },
            "normalized_location": normalized_location,
            "location_suggestions": suggestions,
            "predicted_price": round(predicted_price),
            "predicted_price_cr": round(predicted_price / 10_000_000, 2),
            "insight": build_location_insight(normalized_location),
            "model": type(final_estimator).__name__,
            "note": PRICE_NOTE,
        }
    )


@app.post("/compare-locations")
def compare_location_prices():
    data = request.get_json(silent=True) or {}

    try:
        area = parse_positive_float(data, "area")
        bathroom = parse_positive_float(data, "bathroom")
        bhk_type = str(data.get("bhk_type", "")).strip()
        furnishing = str(data.get("furnishing", "")).strip()
        requested_locations = data.get("locations", [])

        if not bhk_type:
            raise ValueError("bhk_type is required")
        if not furnishing:
            raise ValueError("furnishing is required")
        if not isinstance(requested_locations, list):
            raise ValueError("locations must be a list")

        requested_locations = [
            str(location).strip()
            for location in requested_locations
            if str(location).strip()
        ]
        if len(requested_locations) < 2:
            raise ValueError("enter at least 2 locations to compare")
        if len(requested_locations) > 5:
            raise ValueError("compare up to 5 locations at a time")

        results = compare_locations(
            area=area,
            bhk_type=bhk_type,
            furnishing=furnishing,
            bathroom=bathroom,
            requested_locations=requested_locations,
            predict_price=predict_price,
            build_location_insight=build_location_insight,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(
        {
            "input": {
                "area": area,
                "bhk_type": bhk_type,
                "furnishing": furnishing,
                "bathroom": bathroom,
                "locations": requested_locations,
            },
            "results": results,
            "model": type(final_estimator).__name__,
            "note": PRICE_NOTE,
        }
    )


@app.post("/similar-properties")
def similar_properties():
    data = request.get_json(silent=True) or {}

    try:
        area = parse_positive_float(data, "area")
        bathroom = parse_positive_float(data, "bathroom")
        location = str(data.get("location", "")).strip()
        bhk_type = str(data.get("bhk_type", "")).strip()
        furnishing = str(data.get("furnishing", "")).strip()
        limit = data.get("limit", 5)

        if not location:
            raise ValueError("location is required")
        if not bhk_type:
            raise ValueError("bhk_type is required")
        if not furnishing:
            raise ValueError("furnishing is required")

        try:
            limit = max(1, min(int(limit), 10))
        except (TypeError, ValueError):
            limit = 5

        normalized_location, suggestions = resolve_selected_location(location)
        if not normalized_location:
            return jsonify(
                {
                    "error": "location must be selected from available dataset locations",
                    "requires_location_selection": True,
                    "location_suggestions": suggestions,
                }
            ), 400

        results = find_similar_properties(
            records=property_records,
            area=area,
            location=normalized_location,
            bhk_type=bhk_type,
            furnishing=furnishing,
            bathroom=bathroom,
            limit=limit,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(
        {
            "input": {
                "area": area,
                "location": location,
                "bhk_type": bhk_type,
                "furnishing": furnishing,
                "bathroom": bathroom,
            },
            "normalized_location": normalized_location,
            "results": results,
        }
    )


@app.post("/budget-finder")
def budget_finder():
    data = request.get_json(silent=True) or {}

    try:
        budget_cr = parse_positive_float(data, "budget_cr")
        area = parse_positive_float(data, "area")
        bathroom = parse_positive_float(data, "bathroom")
        bhk_type = str(data.get("bhk_type", "")).strip()
        furnishing = str(data.get("furnishing", "")).strip()
        limit = data.get("limit", 12)

        if not bhk_type:
            raise ValueError("bhk_type is required")
        if not furnishing:
            raise ValueError("furnishing is required")

        try:
            limit = max(1, min(int(limit), 25))
        except (TypeError, ValueError):
            limit = 12

        budget = budget_cr * 10_000_000
        results = find_budget_locations_batch(
            budget=budget,
            area=area,
            bhk_type=bhk_type,
            furnishing=furnishing,
            bathroom=bathroom,
            locations=locations,
            model=model,
            location_rate_map=location_rate_map,
            global_price_per_sqft=global_price_per_sqft,
            build_location_insight=build_location_insight,
            prediction_location_fallbacks=PREDICTION_LOCATION_FALLBACKS,
            limit=limit,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(
        {
            "input": {
                "budget_cr": budget_cr,
                "budget": round(budget),
                "area": area,
                "bhk_type": bhk_type,
                "furnishing": furnishing,
                "bathroom": bathroom,
            },
            "results": results,
            "model": type(final_estimator).__name__,
            "note": PRICE_NOTE,
        }
    )


if __name__ == "__main__":
    app.run(debug=False, use_reloader=False)
