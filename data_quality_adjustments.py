MANUAL_LOCATION_RATE_OVERRIDES = {
    # Raw row likely has a missing decimal: Rs 6475 Cr for 1850 sqft.
    # Use the other valid Kanjurmarg listing: Rs 4.75 Cr / 1574 sqft.
    "Kanjurmarg": 30178,
    # Raw area is 35 sqm, but the app/model parses only the number.
    # Rs 75 Lac / (35 sqm * 10.7639 sqft/sqm).
    "Poisar": 19910,
}


PREDICTION_LOCATION_FALLBACKS = {
    # Kanjurmarg's trained category was polluted by the Rs 6475 Cr row.
    # Vikhroli is nearby and avoids using that bad categorical branch.
    "Kanjurmarg": "Vikhroli",
}
