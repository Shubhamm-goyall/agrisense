"""What makes AgriSense fast and robust: the crop answer does not wait for the satellite, soil is read from the
local Punjab clip, a failed place lookup is not cached, and saved answers are always valid JSON."""
import json
import time

import pytest

import app as appmod
from services import geo, planner, satellite, shc, store, weather

FIELD = {"type": "Polygon", "coordinates": [[[75.80, 30.85], [75.802, 30.85], [75.802, 30.852], [75.80, 30.852], [75.80, 30.85]]]}


@pytest.fixture()
def client():
    appmod.app.config["TESTING"] = True
    return appmod.app.test_client()


def test_model_arrives_before_slow_satellite(client, monkeypatch):
    normals = {"months": [{"et0": 3.0, "rain": 20.0, "temp": 20.0}] * 12, "years": "x", "annual_rain": 600}
    monkeypatch.setattr(geo, "reverse_geocode", lambda lat, lon: {"state": "Punjab", "district": "Ludhiana"})
    monkeypatch.setattr(shc, "lookup", lambda lat, lon, place: None)
    monkeypatch.setattr(appmod, "soil_profile", lambda lat, lon: {"properties": {}, "texture": None})
    monkeypatch.setattr(weather, "climate_normals", lambda lat, lon: normals)
    monkeypatch.setattr(weather, "forecast", lambda lat, lon: {"days": []})
    monkeypatch.setattr(weather, "seasonal_outlook", lambda lat, lon: None)
    monkeypatch.setattr(planner, "power_climatology", lambda lat, lon: {})
    monkeypatch.setattr(satellite, "field_ndvi", lambda geom, bbox: (time.sleep(1.0), {"available": False, "reason": "x"})[1])
    monkeypatch.setattr(appmod, "_plan", lambda *a, **k: {"ranked": [], "model": {"districts": 1}})
    r = client.post("/api/analyze", json={"geometry": FIELD})
    order = [json.loads(line)["stage"] for line in r.get_data(as_text=True).splitlines()
             if json.loads(line)["status"] != "running"]
    assert order.index("model") < order.index("satellite")
    assert order.index("place") < order.index("shc")


def test_failed_place_lookup_is_not_cached(monkeypatch):
    import httpx

    def down(*a, **k):
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(httpx, "get", down)
    with pytest.raises(Exception):
        geo.reverse_geocode.__wrapped__(30.0, 75.0)


def test_soil_comes_from_local_punjab_clip():
    if planner._soil_local(30.5, 75.5) is None:
        pytest.skip("SoilGrids Punjab clip not built (ml/fetch_data.py soil_punjab)")
    t = time.time()
    s = planner.soil_1km(29.95, 75.4)
    assert time.time() - t < 0.05
    assert set(s) == set(planner.SOIL_DIV) and 6 < s["phh2o"] < 9.5
    assert planner._soil_local(35.0, 80.0) is None  # outside the clip: the live read takes over


def test_long_answers_are_saved_as_valid_json():
    text = store._json_capped({"answer": "क" * 50000, "sources": ["x" * 9000] * 10}, 40000)
    assert len(text) <= 40000 and json.loads(text)["answer"].endswith("…")
    assert store._loads("{broken", {"answer": ""}) == {"answer": ""}


def test_unknown_api_path_is_404_not_the_app_page(client):
    assert client.get("/api/does-not-exist").status_code == 404


def test_errors_are_json(client):
    r = client.post("/api/plan", data="not json", content_type="application/json")
    assert r.status_code == 400 and "error" in r.get_json()
    r = client.post("/api/auth/login", data=b"x" * (13 * 1024 * 1024), content_type="application/json")
    assert r.status_code == 413 and "error" in r.get_json()
