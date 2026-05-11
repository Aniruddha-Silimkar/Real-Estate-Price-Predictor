import csv
import json
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import matplotlib.pyplot as plt


LOCATIONS_FILE = Path("locations_list.txt")
CACHE_FILE = Path("sample_location_geocode_cache.json")
OUTPUT_CSV = Path("sample_mumbai_location_geocodes.csv")
OUTPUT_IMAGE = Path("sample_mumbai_location_coverage.png")


MUMBAI_BOUNDS = {
    "min_lat": 18.80,
    "max_lat": 19.35,
    "min_lon": 72.75,
    "max_lon": 73.15,
}


def read_locations():
    return [line.strip() for line in LOCATIONS_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_cache():
    if CACHE_FILE.exists():
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    return {}


def save_cache(cache):
    CACHE_FILE.write_text(json.dumps(cache, indent=2), encoding="utf-8")


def geocode_location(location):
    query = f"{location}, Mumbai, Maharashtra, India"
    params = urlencode(
        {
            "q": query,
            "format": "json",
            "limit": 1,
            "addressdetails": 0,
        }
    )
    url = f"https://nominatim.openstreetmap.org/search?{params}"
    request = Request(
        url,
        headers={
            "User-Agent": "dm-project-location-coverage-map/1.0",
        },
    )
    with urlopen(request, timeout=20) as response:
        data = json.loads(response.read().decode("utf-8"))

    if not data:
        return None

    result = data[0]
    return {
        "lat": float(result["lat"]),
        "lon": float(result["lon"]),
        "display_name": result.get("display_name", ""),
    }


def is_in_mumbai_area(lat, lon):
    return (
        MUMBAI_BOUNDS["min_lat"] <= lat <= MUMBAI_BOUNDS["max_lat"]
        and MUMBAI_BOUNDS["min_lon"] <= lon <= MUMBAI_BOUNDS["max_lon"]
    )


def main():
    locations = read_locations()
    cache = load_cache()
    rows = []

    for index, location in enumerate(locations, start=1):
        cached_item = cache.get(location)
        should_retry = (
            location not in cache
            or cached_item is None
            or (isinstance(cached_item, dict) and "error" in cached_item)
        )

        if should_retry:
            print(f"[{index}/{len(locations)}] Geocoding {location}")
            try:
                cache[location] = geocode_location(location)
            except Exception as exc:
                cache[location] = {"error": exc.__class__.__name__}
            save_cache(cache)
            time.sleep(1.1)
        else:
            print(f"[{index}/{len(locations)}] Cached {location}")

        item = cache.get(location)
        if item and "lat" in item and "lon" in item:
            rows.append(
                {
                    "location": location,
                    "lat": item["lat"],
                    "lon": item["lon"],
                    "in_mumbai_bounds": is_in_mumbai_area(item["lat"], item["lon"]),
                    "display_name": item.get("display_name", ""),
                }
            )
        else:
            rows.append(
                {
                    "location": location,
                    "lat": "",
                    "lon": "",
                    "in_mumbai_bounds": False,
                    "display_name": "",
                }
            )

    with OUTPUT_CSV.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["location", "lat", "lon", "in_mumbai_bounds", "display_name"],
        )
        writer.writeheader()
        writer.writerows(rows)

    plotted = [row for row in rows if row["lat"] != "" and row["lon"] != "" and row["in_mumbai_bounds"]]
    outside = [row for row in rows if row["lat"] != "" and row["lon"] != "" and not row["in_mumbai_bounds"]]
    missing = [row for row in rows if row["lat"] == "" or row["lon"] == ""]

    plt.figure(figsize=(9, 12))
    plt.scatter(
        [row["lon"] for row in plotted],
        [row["lat"] for row in plotted],
        s=22,
        alpha=0.75,
        color="#2563eb",
        edgecolors="white",
        linewidths=0.4,
        label=f"Mapped in Mumbai bounds ({len(plotted)})",
    )

    if outside:
        plt.scatter(
            [row["lon"] for row in outside],
            [row["lat"] for row in outside],
            s=26,
            alpha=0.75,
            color="#dc2626",
            edgecolors="white",
            linewidths=0.4,
            label=f"Geocoded outside bounds ({len(outside)})",
        )

    plt.xlim(MUMBAI_BOUNDS["min_lon"], MUMBAI_BOUNDS["max_lon"])
    plt.ylim(MUMBAI_BOUNDS["min_lat"], MUMBAI_BOUNDS["max_lat"])
    plt.title("Mumbai Property Dataset Location Coverage", fontsize=16, weight="bold")
    plt.xlabel("Longitude")
    plt.ylabel("Latitude")
    plt.grid(True, alpha=0.25)
    plt.legend(loc="lower right")
    plt.text(
        MUMBAI_BOUNDS["min_lon"] + 0.01,
        MUMBAI_BOUNDS["min_lat"] + 0.01,
        f"Total locations: {len(locations)} | Missing geocodes: {len(missing)}",
        fontsize=10,
        bbox={"facecolor": "white", "alpha": 0.8, "edgecolor": "#d1d5db"},
    )
    plt.tight_layout()
    plt.savefig(OUTPUT_IMAGE, dpi=200)

    print(f"Saved map: {OUTPUT_IMAGE}")
    print(f"Saved geocodes: {OUTPUT_CSV}")
    print(f"Mapped in Mumbai bounds: {len(plotted)}")
    print(f"Geocoded outside bounds: {len(outside)}")
    print(f"Missing geocodes: {len(missing)}")


if __name__ == "__main__":
    main()
