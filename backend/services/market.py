"""
Live mandi prices and weather alerts.

Mandi prices: data.gov.in "Current Daily Price of Various Commodities from Various Markets (Mandi)"
(Agmarknet). Set DATA_GOV_IN_KEY to your own key; without it the public sample key is used, which
returns at most 10 records per call. Punjab markets first; if Punjab reported no arrivals today, the
latest all-India records are shown and labelled as such.

Weather alerts: transparent rules on the 7-day forecast, keyed for translation in the UI.
"""
from __future__ import annotations

import os
import statistics

import httpx

from .cache import cached

RESOURCE = "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070"
SAMPLE_KEY = "579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b"  # published by data.gov.in for testing
COMMODITY = {
    "wheat": "Wheat", "rice": "Paddy(Dhan)(Common)", "maize": "Maize", "cotton": "Cotton", "mustard": "Mustard",
    "gram": "Bengal Gram(Gram)(Whole)", "barley": "Barley (Jau)", "bajra": "Bajra(Pearl Millet/Cumbu)",
    "moong": "Green Gram (Moong)(Whole)", "urad": "Black Gram (Urd Beans)(Whole)", "arhar": "Arhar (Tur/Red Gram)(Whole)",
    "masoor": "Lentil (Masur)(Whole)", "groundnut": "Groundnut", "sesamum": "Sesamum(Sesame,Gingelly,Til)",
    "sunflower": "Sunflower", "soybean": "Soyabean", "jowar": "Jowar(Sorghum)", "guar": "Guar Seed(Cluster Beans Seed)",
    "peas": "Peas(Dry)",
}


def _get(filters: dict) -> list[dict]:
    params = {"api-key": os.environ.get("DATA_GOV_IN_KEY", SAMPLE_KEY), "format": "json", "limit": 10}
    params.update({f"filters[{k}]": v for k, v in filters.items()})
    last = None
    for attempt in range(2):
        try:
            # data.gov.in stalls on httpx's default User-Agent; identify the client explicitly
            r = httpx.get(RESOURCE, params=params, timeout=25,
                          headers={"User-Agent": "AgriSense/2.0 academic crop advisory prototype", "Accept": "application/json"})
            r.raise_for_status()
            return r.json().get("records", [])
        except Exception as e:  # data.gov.in is occasionally slow; one retry
            last = e
    raise last


@cached(ttl=6 * 3600, persist="mandi_price")
def price(crop: str, state: str = "Punjab") -> dict | None:
    name = COMMODITY.get(crop)
    if not name:
        return None
    scope, recs = state, _get({"state": state, "commodity": name})
    if not recs:
        scope, recs = "India", _get({"commodity": name})
    recs = [r for r in recs if float(r.get("modal_price") or 0) > 0]
    if not recs:
        return {"crop": crop, "available": False}
    modal = [float(r["modal_price"]) for r in recs]
    return {
        "crop": crop, "available": True, "scope": scope, "n": len(recs),
        "modal_median": round(statistics.median(modal)), "min": round(min(float(r["min_price"]) for r in recs)),
        "max": round(max(float(r["max_price"]) for r in recs)), "date": recs[0].get("arrival_date"),
        "markets": [{"market": r["market"], "district": r["district"], "state": r["state"], "variety": r.get("variety"),
                     "modal": float(r["modal_price"])}
                    for r in recs[:5]],
        "source": "Agmarknet via data.gov.in (Current Daily Price of Various Commodities)",
    }


_MONTHLY = None


def monthly(crop: str, state: str = "Punjab") -> dict:
    """Latest official monthly average (Agmarknet 2.0, bundled) for when the live daily feed is down or
    unreachable (data.gov.in refuses connections from servers outside India)."""
    global _MONTHLY
    if _MONTHLY is None:
        import json
        from pathlib import Path
        p = Path(__file__).resolve().parents[2] / "data" / "features" / "mandi_monthly_agmarknet.json"
        _MONTHLY = json.loads(p.read_text()) if p.exists() else {}
    rec = _MONTHLY.get(COMMODITY.get(crop, ""))
    if not rec or state != rec.get("state") or not rec.get("monthly"):
        return {"crop": crop, "available": False, "error": "Mandi price service did not respond"}
    month = max(rec["monthly"])
    import datetime as dt
    label = dt.date(int(month[:4]), int(month[5:7]), 1).strftime("%b %Y")
    return {"crop": crop, "available": True, "monthly": True, "scope": rec["state"], "n": 0,
            "modal_median": round(rec["monthly"][month]), "date": label, "markets": [],
            "source": "Agmarknet 2.0, state monthly average"}


def alerts(forecast: dict, crop: str | None, season: str | None) -> list[dict]:
    """Rule-based alerts for the next 7 days. Each has a key the UI translates, plus the numbers behind it."""
    if not forecast or not forecast.get("days"):
        return []
    days = forecast["days"]
    out = []
    rain3 = sum((d.get("rain") or 0) for d in days[:3])
    if rain3 >= 10:
        out.append({"key": "rain", "level": "info", "mm": round(rain3)})
    frost = [d for d in days if (d.get("tmin") is not None and d["tmin"] <= 2)]
    if frost:
        out.append({"key": "frost", "level": "warn", "date": frost[0]["date"], "t": frost[0]["tmin"]})
    heat_wheat = [d for d in days if crop == "wheat" and d.get("tmax") and d["tmax"] >= 32 and d["date"][5:7] in ("02", "03", "04")]
    if heat_wheat:
        out.append({"key": "wheat_heat", "level": "warn", "date": heat_wheat[0]["date"], "t": heat_wheat[0]["tmax"]})
    hot = [d for d in days if d.get("tmax") and d["tmax"] >= 42]
    if hot:
        out.append({"key": "heat", "level": "warn", "date": hot[0]["date"], "t": hot[0]["tmax"]})
    if (forecast.get("now") or {}).get("wind", 0) and forecast["now"]["wind"] >= 25:
        out.append({"key": "wind", "level": "info", "kmh": forecast["now"]["wind"]})
    if not out:
        out.append({"key": "calm", "level": "ok"})
    return out
