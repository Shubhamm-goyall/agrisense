"""Service area: AgriSense is built and validated for Punjab only (map, search, fields, analysis)."""
from __future__ import annotations

import json
from pathlib import Path

from shapely.geometry import Point, shape
from shapely.prepared import prep

PATH = Path(__file__).resolve().parents[2] / "data" / "features" / "punjab_boundary.geojson"
FEATURE = json.loads(PATH.read_text())
SHAPE = shape(FEATURE["geometry"])
_PREP = prep(SHAPE)
BBOX = list(SHAPE.bounds)  # lon0, lat0, lon1, lat1
MESSAGE = "AgriSense currently works for fields in Punjab only."


def contains(lon: float, lat: float) -> bool:
    return _PREP.contains(Point(lon, lat))


def field_inside(geojson: dict) -> bool:
    """The whole field (every corner) must lie in Punjab."""
    poly = shape(geojson)
    return _PREP.contains(poly)
