"""Field geometry and place lookup."""
from __future__ import annotations

import httpx
from pyproj import Geod
from shapely.geometry import shape

from .cache import cached

UA = {"User-Agent": "AgriSense/2.0 (academic crop advisory prototype)"}
GEOD = Geod(ellps="WGS84")


def field_geometry(geojson: dict) -> dict:
    poly = shape(geojson)
    if not poly.is_valid or poly.is_empty:
        raise ValueError("Field outline is not a valid polygon")
    area_m2, perim_m = GEOD.geometry_area_perimeter(poly)
    area_m2 = abs(area_m2)
    c = poly.centroid
    return {
        "centroid": [c.x, c.y],
        "bbox": list(poly.bounds),
        "area_m2": area_m2,
        "area_ha": area_m2 / 10_000,
        "area_acre": area_m2 / 4046.8564,
        "perimeter_m": perim_m,
    }


@cached(ttl=86400 * 30, persist="reverse_geocode")
def reverse_geocode(lat: float, lon: float) -> dict:
    """Village, district and state for a point. A failed lookup raises (so an empty answer is never cached for
    30 days); the caller carries on without a place name."""
    r = httpx.get("https://nominatim.openstreetmap.org/reverse",
                  params={"lat": lat, "lon": lon, "format": "json", "zoom": 14, "accept-language": "en"},
                  headers=UA, timeout=12)
    r.raise_for_status()
    a = r.json().get("address", {})
    return {
        "village": a.get("village") or a.get("town") or a.get("city") or a.get("hamlet")
                   or a.get("suburb"),
        "district": a.get("state_district") or a.get("county") or a.get("city_district"),
        "state": a.get("state"),
        "country": a.get("country"),
        "country_code": (a.get("country_code") or "").upper(),
    }


def search_places(q: str, bbox: list[float] | None = None) -> list[dict]:
    """Nominatim search; with bbox (lon0, lat0, lon1, lat1) results are restricted to that box."""
    params = {"q": q, "format": "json", "limit": 8, "accept-language": "en", "countrycodes": "in"}
    if bbox:
        params.update({"viewbox": f"{bbox[0]},{bbox[3]},{bbox[2]},{bbox[1]}", "bounded": 1})
    r = httpx.get("https://nominatim.openstreetmap.org/search", params=params, headers=UA, timeout=12)
    return [{"name": p["display_name"], "lat": float(p["lat"]), "lon": float(p["lon"]),
             "bbox": [float(v) for v in p.get("boundingbox", [])]} for p in r.json()]
