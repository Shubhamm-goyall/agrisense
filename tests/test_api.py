"""API, accounts and security: runs against an isolated SQLite DB (see conftest.py)."""
import pytest

import app as appmod
from services import shc


@pytest.fixture()
def client():
    appmod.app.config["TESTING"] = True
    return appmod.app.test_client()


def _register(client, phone="9876543210", pin="1234", name="Gurpreet"):
    return client.post("/api/auth/register", json={"phone": phone, "pin": pin, "name": name})


def test_health_and_knowledge(client):
    assert client.get("/api/health").get_json()["ok"] is True
    k = client.get("/api/knowledge").get_json()
    assert "wheat" in k["crops"] and len(k["intercropping"]) >= 10
    assert k["crops"]["wheat"]["fertilizer"]["ref"].startswith("PAU")


def test_model_card_has_experiments(client):
    m = client.get("/api/model").get_json()
    assert m["classification"] and m["experiments"]["calibration"]["ece"] < 0.05


def test_register_login_and_validation(client):
    assert _register(client, phone="12345").status_code == 400
    assert _register(client, pin="12").status_code == 400
    r = _register(client, phone="9876500002")
    assert r.status_code == 201 and r.get_json()["token"]
    assert _register(client, phone="9876500002").status_code == 409
    assert client.post("/api/auth/login", json={"phone": "+91 98765 00002", "pin": "1234"}).status_code == 200
    assert client.post("/api/auth/login", json={"phone": "9876500002", "pin": "0000"}).status_code == 401


def test_pin_lockout_after_five_failures(client):
    _register(client, phone="9876500003")
    for _ in range(5):
        client.post("/api/auth/login", json={"phone": "9876500003", "pin": "9999"})
    assert client.post("/api/auth/login", json={"phone": "9876500003", "pin": "1234"}).status_code == 429


def test_fields_are_private_per_user(client):
    a = _register(client, phone="9876500004").get_json()["token"]
    b = _register(client, phone="9876500005").get_json()["token"]
    geom = {"type": "Polygon", "coordinates": [[[75.70, 30.80], [75.71, 30.80], [75.71, 30.81], [75.70, 30.80]]]}
    r = client.post("/api/fields", json={"name": "A's field", "geometry": geom}, headers={"Authorization": f"Bearer {a}"})
    fid = r.get_json()["id"]
    assert client.get("/api/fields").status_code == 401
    assert len(client.get("/api/fields", headers={"Authorization": f"Bearer {b}"}).get_json()) == 0
    assert client.delete(f"/api/fields/{fid}", headers={"Authorization": f"Bearer {b}"}).status_code == 404
    assert client.get("/api/fields", headers={"Authorization": f"Bearer {a}"}).get_json()[0]["name"] == "A's field"


def test_field_outside_india_rejected(client):
    t = _register(client, phone="9876500006").get_json()["token"]
    geom = {"type": "Polygon", "coordinates": [[[2.0, 48.0], [2.1, 48.0], [2.1, 48.1], [2.0, 48.0]]]}
    assert client.post("/api/fields", json={"geometry": geom}, headers={"Authorization": f"Bearer {t}"}).status_code == 400


def test_tampered_token_rejected(client):
    t = _register(client, phone="9876500007").get_json()["token"]
    assert client.get("/api/me", headers={"Authorization": f"Bearer {t[:-3]}abc"}).status_code == 401


def test_shc_shares_sum_to_one():
    if not shc.VILLAGES:
        pytest.skip("SHC extract not present")
    v = next(iter(shc.VILLAGES.values()))
    for n in shc._summarise([v]):
        assert abs(sum(n["shares"].values()) - 1) < 1e-9


def test_shc_falls_back_to_district():
    if not shc.VILLAGES:
        pytest.skip("SHC extract not present")
    r = shc.lookup(29.0, 70.0, {"village": "Nowhere", "district": "Ludhiana"})  # far from any tested village
    assert r["level"] == "district" and r["district"] == "Ludhiana"


def test_history_deduplicates_repeats(client):
    t = _register(client, phone="9876500008").get_json()["token"]
    h = {"Authorization": f"Bearer {t}"}
    body = {"season": "Rabi", "objective": "balanced", "top_crop": "wheat"}
    a = client.post("/api/history", json=body, headers=h).get_json()["id"]
    b = client.post("/api/history", json=body, headers=h).get_json()["id"]
    assert a == b and len(client.get("/api/history", headers=h).get_json()) == 1


def test_prefill_detects_water_source(client):
    r = client.post("/api/prefill", json={"lat": 30.80, "lon": 75.70}).get_json()
    assert r["season"] in ("Kharif", "Rabi", "Zaid")
    if r["irrigation"]:
        assert r["irrigation"] == "assured" and r["district"] == "Ludhiana"


def test_planning_season_boundaries():
    import datetime as dt
    assert appmod.planning_season(dt.date(2026, 12, 4)) == "Rabi"
    assert appmod.planning_season(dt.date(2027, 2, 1)) == "Zaid"
    assert appmod.planning_season(dt.date(2027, 5, 20)) == "Kharif"


def test_token_for_deleted_account_is_rejected(client):
    from services import store
    t = _register(client, phone="9876500009").get_json()["token"]
    with store.db() as con:
        con.execute("DELETE FROM users WHERE phone='9876500009'")
    r = client.post("/api/history", json={"top_crop": "wheat"}, headers={"Authorization": f"Bearer {t}"})
    assert r.status_code == 401


def test_punjab_geolock(client):
    from services import region
    assert region.contains(75.70, 30.80)          # Ludhiana
    assert not region.contains(76.98, 29.69)      # Karnal, Haryana
    t = _register(client, phone="9876500010").get_json()["token"]
    haryana = {"type": "Polygon", "coordinates": [[[76.98, 29.69], [76.99, 29.69], [76.99, 29.70], [76.98, 29.69]]]}
    assert client.post("/api/fields", json={"geometry": haryana}, headers={"Authorization": f"Bearer {t}"}).status_code == 400
    assert client.post("/api/prefill", json={"lat": 29.69, "lon": 76.98}).status_code == 400
    r = client.post("/api/analyze", json={"geometry": haryana})
    first = r.get_data(as_text=True).splitlines()[0]
    assert '"error"' in first and "Punjab" in first


# ---- bad requests get a clear 400, never a server error
@pytest.mark.parametrize("path,body", [
    ("/api/analyze", {}),
    ("/api/analyze", {"geometry": {"type": "Point", "coordinates": [75.8, 30.8]}}),
    ("/api/plan", {}),
    ("/api/yearplan", {"lat": "x", "lon": 75}),
    ("/api/alerts", {}),
    ("/api/alternatives", {"lat": 95, "lon": 75}),
    ("/api/prefill", {"lon": 75}),
])
def test_bad_input_is_400(client, path, body):
    r = client.post(path, json=body)
    assert r.status_code == 400
    assert r.get_json()["error"]


def test_analyze_refuses_huge_outline(client):
    d = 0.3  # a whole district, far beyond one field
    geom = {"type": "Polygon", "coordinates": [[[75.5, 30.6], [75.5 + d, 30.6], [75.5 + d, 30.6 + d], [75.5, 30.6 + d], [75.5, 30.6]]]}
    lines = [l for l in client.post("/api/analyze", json={"geometry": geom}).get_data(as_text=True).splitlines() if l.strip()]
    import json as _json
    first = _json.loads(lines[0])
    assert first["stage"] == "field" and first["status"] == "error" and "acres" in first["data"]["message"]
    assert len(lines) == 1
