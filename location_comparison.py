def compare_locations(
    *,
    area,
    bhk_type,
    furnishing,
    bathroom,
    requested_locations,
    predict_price,
    build_location_insight,
):
    normalized_results = []
    seen_locations = set()

    for requested_location in requested_locations:
        predicted_price, normalized_location, suggestions = predict_price(
            area=area,
            location=requested_location,
            bhk_type=bhk_type,
            furnishing=furnishing,
            bathroom=bathroom,
        )

        if normalized_location in seen_locations:
            continue

        seen_locations.add(normalized_location)
        insight = build_location_insight(normalized_location)
        normalized_results.append(
            {
                "requested_location": requested_location,
                "location": normalized_location,
                "location_suggestions": suggestions,
                "predicted_price": round(float(predicted_price)),
                "predicted_price_cr": round(float(predicted_price) / 10_000_000, 2),
                "insight": insight,
            }
        )

    normalized_results.sort(key=lambda item: item["predicted_price"])

    if normalized_results:
        normalized_results[0]["label"] = "Best value"
        for result in normalized_results[1:]:
            result["label"] = ""

    return normalized_results
