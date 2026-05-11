def find_budget_locations(
    *,
    budget,
    area,
    bhk_type,
    furnishing,
    bathroom,
    locations,
    predict_price,
    build_location_insight,
    limit=12,
):
    matches = []
    seen_locations = set()

    for location in locations:
        predicted_price, normalized_location, suggestions = predict_price(
            area=area,
            location=location,
            bhk_type=bhk_type,
            furnishing=furnishing,
            bathroom=bathroom,
        )

        if normalized_location in seen_locations:
            continue

        seen_locations.add(normalized_location)
        difference = float(budget) - float(predicted_price)
        if difference >= 0:
            fit = "Under budget"
        elif abs(difference) <= float(budget) * 0.1:
            fit = "Slightly above"
        else:
            continue

        matches.append(
            {
                "location": normalized_location,
                "location_suggestions": suggestions,
                "predicted_price": round(float(predicted_price)),
                "predicted_price_cr": round(float(predicted_price) / 10_000_000, 2),
                "budget_difference": round(difference),
                "budget_difference_cr": round(difference / 10_000_000, 2),
                "fit": fit,
                "insight": build_location_insight(normalized_location),
            }
        )

    matches.sort(
        key=lambda item: (
            0 if item["budget_difference"] >= 0 else 1,
            abs(item["budget_difference"]),
            item["predicted_price"],
        )
    )
    return matches[:limit]


def find_budget_locations_batch(
    *,
    budget,
    area,
    bhk_type,
    furnishing,
    bathroom,
    locations,
    model,
    location_rate_map,
    global_price_per_sqft,
    build_location_insight,
    prediction_location_fallbacks=None,
    limit=12,
):
    import pandas as pd

    prediction_location_fallbacks = prediction_location_fallbacks or {}
    unique_locations = list(dict.fromkeys(locations))
    model_locations = [
        prediction_location_fallbacks.get(location, location)
        for location in unique_locations
    ]

    properties = pd.DataFrame(
        {
            "area": [area] * len(unique_locations),
            "location": model_locations,
            "bhk_type": [str(bhk_type).strip()] * len(unique_locations),
            "furnishing": [str(furnishing).strip()] * len(unique_locations),
            "bathroom": [bathroom] * len(unique_locations),
        }
    )
    properties["location_avg_price_per_sqft"] = [
        float(location_rate_map.get(location, global_price_per_sqft))
        for location in unique_locations
    ]

    predictions = model.predict(properties)
    matches = []

    for location, predicted_price in zip(unique_locations, predictions):
        difference = float(budget) - float(predicted_price)
        if difference >= 0:
            fit = "Under budget"
        elif abs(difference) <= float(budget) * 0.1:
            fit = "Slightly above"
        else:
            continue

        matches.append(
            {
                "location": location,
                "location_suggestions": [],
                "predicted_price": round(float(predicted_price)),
                "predicted_price_cr": round(float(predicted_price) / 10_000_000, 2),
                "budget_difference": round(difference),
                "budget_difference_cr": round(difference / 10_000_000, 2),
                "fit": fit,
                "insight": build_location_insight(location),
            }
        )

    matches.sort(
        key=lambda item: (
            0 if item["budget_difference"] >= 0 else 1,
            abs(item["budget_difference"]),
            item["predicted_price"],
        )
    )
    return matches[:limit]
