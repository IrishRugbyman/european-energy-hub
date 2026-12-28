"""Add the areas the Electricity Maps zones leave out of a price zone they belong to.

Luxembourg clears in DE-LU and Northern Ireland in the all-island SEM (IE-SEM). Both were blank on
the map. Their outlines come from the vendored countries.geojson. Safe to run twice.
Usage: python3 scripts/extend_bidding_zones.py (from frontend/)
"""

import json
from pathlib import Path

GEO = Path(__file__).resolve().parent.parent / "public" / "geo"
# country, price zone, bounding box that picks the polygons (west, south, east, north)
PARTS = [("LU", "DE-LU", (5.5, 49.3, 6.7, 50.3)), ("GB", "IE-SEM", (-8.3, 53.9, -5.3, 55.4))]


def polygons(geometry: dict) -> list:
    """The polygons of a Polygon or MultiPolygon."""
    c = geometry["coordinates"]
    return c if geometry["type"] == "MultiPolygon" else [c]


def inside(poly: list, box: tuple) -> bool:
    """Whether the whole outer ring is in the box."""
    w, s, e, n = box
    return all(w <= x <= e and s <= y <= n for x, y in poly[0])


def main() -> None:
    """Rewrite bidding_zones.geojson with the missing parts."""
    countries = json.loads((GEO / "countries.geojson").read_text())["features"]
    path = GEO / "bidding_zones.geojson"
    zones = json.loads(path.read_text())
    for iso, zone, box in PARTS:
        src = next(f for f in countries if f["properties"]["ISO_A2"] == iso)
        dst = next(f for f in zones["features"] if f["properties"]["zone"] == zone)
        have = polygons(dst["geometry"])
        new = [p for p in polygons(src["geometry"]) if inside(p, box) and p not in have]
        dst["geometry"] = {"type": "MultiPolygon", "coordinates": have + new}
        print(f"{zone}: +{len(new)} polygons from {iso}")
    path.write_text(json.dumps(zones, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
