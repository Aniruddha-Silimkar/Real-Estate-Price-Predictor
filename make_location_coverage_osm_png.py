import csv
import math
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen

import matplotlib.pyplot as plt
from PIL import Image


INPUT_CSV = Path("sample_mumbai_location_geocodes.csv")
OUTPUT_IMAGE = Path("sample_mumbai_location_coverage_osm.png")
TILE_CACHE = Path("sample_osm_tile_cache")

# Mumbai/MMR view. This intentionally includes western suburbs, Thane side,
# Navi Mumbai, Mira-Bhayandar, Vasai/Virar, and South Mumbai.
BOUNDS = {
    "min_lat": 18.82,
    "max_lat": 19.55,
    "min_lon": 72.55,
    "max_lon": 73.25,
}
ZOOM = 11
TILE_SIZE = 256


def lonlat_to_tile(lon, lat, zoom):
    lat_rad = math.radians(lat)
    n = 2 ** zoom
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return x, y


def tile_to_lonlat(x, y, zoom):
    n = 2 ** zoom
    lon = x / n * 360.0 - 180.0
    lat_rad = math.atan(math.sinh(math.pi * (1 - 2 * y / n)))
    lat = math.degrees(lat_rad)
    return lon, lat


def fetch_tile(x, y, zoom):
    TILE_CACHE.mkdir(exist_ok=True)
    tile_path = TILE_CACHE / f"{zoom}_{x}_{y}.png"
    if tile_path.exists():
        return Image.open(tile_path).convert("RGB")

    url = f"https://tile.openstreetmap.org/{zoom}/{x}/{y}.png"
    request = Request(
        url,
        headers={
            "User-Agent": "dm-project-mumbai-location-coverage/1.0",
        },
    )
    with urlopen(request, timeout=30) as response:
        data = response.read()
    tile_path.write_bytes(data)
    return Image.open(BytesIO(data)).convert("RGB")


def read_points():
    points = []
    with INPUT_CSV.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        for row in reader:
            try:
                lat = float(row["lat"])
                lon = float(row["lon"])
            except (TypeError, ValueError):
                continue
            status = row.get("status")
            in_mumbai_bounds = row.get("in_mumbai_bounds")
            if status and status != "mapped":
                continue
            if in_mumbai_bounds and in_mumbai_bounds.lower() != "true":
                continue
            if (
                BOUNDS["min_lat"] <= lat <= BOUNDS["max_lat"]
                and BOUNDS["min_lon"] <= lon <= BOUNDS["max_lon"]
            ):
                points.append((row["location"], lat, lon))
    return points


def main():
    x_min, y_max = lonlat_to_tile(BOUNDS["min_lon"], BOUNDS["min_lat"], ZOOM)
    x_max, y_min = lonlat_to_tile(BOUNDS["max_lon"], BOUNDS["max_lat"], ZOOM)

    width = (x_max - x_min + 1) * TILE_SIZE
    height = (y_max - y_min + 1) * TILE_SIZE
    mosaic = Image.new("RGB", (width, height), "white")

    for x in range(x_min, x_max + 1):
        for y in range(y_min, y_max + 1):
            print(f"Fetching tile z{ZOOM}/{x}/{y}")
            tile = fetch_tile(x, y, ZOOM)
            mosaic.paste(tile, ((x - x_min) * TILE_SIZE, (y - y_min) * TILE_SIZE))

    left_lon, top_lat = tile_to_lonlat(x_min, y_min, ZOOM)
    right_lon, bottom_lat = tile_to_lonlat(x_max + 1, y_max + 1, ZOOM)
    extent = [left_lon, right_lon, bottom_lat, top_lat]

    points = read_points()

    fig, ax = plt.subplots(figsize=(10, 12))
    ax.imshow(mosaic, extent=extent, origin="upper")

    if points:
        lons = [point[2] for point in points]
        lats = [point[1] for point in points]
        ax.scatter(
            lons,
            lats,
            s=28,
            color="#ef4444",
            alpha=0.85,
            edgecolors="white",
            linewidths=0.45,
            label=f"Dataset locations ({len(points)})",
        )

    ax.set_xlim(BOUNDS["min_lon"], BOUNDS["max_lon"])
    ax.set_ylim(BOUNDS["min_lat"], BOUNDS["max_lat"])
    ax.set_title("Mumbai/MMR Dataset Location Coverage on Map", fontsize=15, weight="bold")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.legend(loc="lower right")
    ax.text(
        BOUNDS["min_lon"] + 0.01,
        BOUNDS["min_lat"] + 0.015,
        "Basemap: OpenStreetMap | Sample artifact",
        fontsize=9,
        bbox={"facecolor": "white", "alpha": 0.75, "edgecolor": "#d1d5db"},
    )
    fig.tight_layout()
    fig.savefig(OUTPUT_IMAGE, dpi=220)
    print(f"Saved {OUTPUT_IMAGE}")


if __name__ == "__main__":
    main()
