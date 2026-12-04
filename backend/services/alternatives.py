"""
Alternatives to wheat and paddy for one field, built only from real, cited data:

* climate twins  – the districts elsewhere in India whose climate, soil and irrigation are closest to this field
                   (NASA POWER + SoilGrids + ICRISAT), and what they actually grow (APY 2012-23, every crop);
* FAO GAEZ v4    – attainable yield of ~35 crops at this point (gravity irrigation, high input, dry matter). GAEZ's
                   irrigated suitability *index* is not used: on current cropland it is nearly identical across crops
                   (it tracks the irrigated cropland share of the cell), so it does not tell crops apart;
* price history  – Agmarknet modal prices in Punjab mandis (data.gov.in archive, sampled): typical / bad / good year;
* economics      – yield (district model, or Punjab Horticulture Dept / PAU survey) x mandi price − cost
                   (CACP, or PAU's Punjab cost survey ratio to the crop it replaces), and FAO-56 water.

Wheat and paddy are valued at MSP (assured procurement). Nothing here is synthetic.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np

from . import planner as P
from .cache import cached

ROOT = Path(__file__).resolve().parents[2]
FEAT = ROOT / "data" / "features"
sys.path.insert(0, str(ROOT / "ml"))
import build_alternatives as BA  # noqa: E402  (same twin features as the offline build)

ALT = json.loads((ROOT / "knowledge" / "alternatives.json").read_text())
EXTRA = ALT["extra"]


def _load(name):
    p = FEAT / name
    return json.loads(p.read_text()) if p.exists() else {}


VEC = _load("district_vectors.json")
MIX = _load("district_crops.json")
GMETA = _load("gaez_punjab.json")
GAEZ = dict(np.load(FEAT / "gaez_punjab.npz")) if (FEAT / "gaez_punjab.npz").exists() else {}
_PRICES_PATH = FEAT / "mandi_history.json"                 # sampled daily records (data.gov.in), fallback
_OFFICIAL_PATH = FEAT / "mandi_monthly_agmarknet.json"      # official monthly state averages (Agmarknet 2.0)
_prices_cache = {"mtime": None, "data": {}}
_official_cache = {"mtime": None, "data": {}}


def prices_version() -> tuple:
    return tuple(f.stat().st_mtime if f.exists() else None for f in (_PRICES_PATH, _OFFICIAL_PATH))


def official() -> dict:
    m = _OFFICIAL_PATH.stat().st_mtime if _OFFICIAL_PATH.exists() else None
    if m != _official_cache["mtime"]:
        _official_cache.update(mtime=m, data=json.loads(_OFFICIAL_PATH.read_text()) if m else {})
    return _official_cache["data"]


def prices() -> dict:
    """Mandi price history; reloaded when the offline build updates the file."""
    m = _PRICES_PATH.stat().st_mtime if _PRICES_PATH.exists() else None
    if m != _prices_cache["mtime"]:
        _prices_cache.update(mtime=m, data=json.loads(_PRICES_PATH.read_text()) if m else {})
    return _prices_cache["data"]


# ------------------------------------------------------------------ climate twins
def twins(clim: dict, soil: dict, irrigation: float, k: int = 8) -> dict:
    v = BA.twin_vector(clim, soil, irrigation)
    feats, mu, sd, w = VEC["features"], np.array(VEC["mean"]), np.array(VEC["std"]), np.array(VEC["weights"])
    x = np.array([np.nan if v[f] is None else v[f] for f in feats], float)
    z = np.where(np.isnan(x), 0.0, (x - mu) / sd)  # unknown value -> treated as average
    keys = list(VEC["districts"])
    M = (np.array([VEC["districts"][key] for key in keys]) - mu) / sd
    d = np.sqrt((((M - z) * w) ** 2).sum(1))
    order = np.argsort(d)
    out = [keys[i] for i in order if not keys[i].startswith("Punjab|") and keys[i] in MIX][:k]
    near_pb = [keys[i] for i in order if keys[i].startswith("Punjab|")][:2]
    scale = float(np.median(d))  # similarity relative to a typical Indian district

    def item(key):
        dist = float(d[keys.index(key)])
        mix = sorted(MIX.get(key, {}).items(), key=lambda kv: -kv[1]["share"])
        return {"key": key, "state": key.split("|")[0], "district": key.split("|")[1],
                "similarity": round(max(0.0, 1 - dist / scale), 2),
                "mix": [{"crop": c, "share": m["share"], "yield_t_ha": m["yield_t_ha"]} for c, m in mix[:8]]}
    return {"twins": [item(k_) for k_ in out], "punjab": [item(k_) for k_ in near_pb]}


def twin_support(tw: dict, apy_name: str | None) -> dict | None:
    if not apy_name:
        return None
    grow = [t for t in tw["twins"] if any(m["crop"] == apy_name for m in t["mix"]) or
            (MIX.get(t["key"], {}).get(apy_name, {}).get("share", 0) >= 0.003)]
    ys = [MIX[t["key"]][apy_name]["yield_t_ha"] for t in grow if MIX[t["key"]].get(apy_name, {}).get("yield_t_ha")]
    return {"n": len(grow), "of": len(tw["twins"]), "districts": [t["district"] for t in grow][:4],
            "yield_t_ha": round(float(np.median(ys)), 2) if ys else None,
            "share": round(float(np.mean([MIX[t["key"]][apy_name]["share"] for t in grow])), 4) if grow else 0.0}


# ------------------------------------------------------------------ FAO GAEZ
def gaez_point(lat: float, lon: float) -> dict:
    if not GAEZ:
        return {}
    a, b, c, d_, e, f = GMETA["transform"]
    col, row = int((lon - c) / a), int((lat - f) / e)
    out = {}
    for code, meta in GMETA["crops"].items():
        arr = GAEZ.get(f"su_{code}")
        if arr is None or not (0 <= row < arr.shape[0] and 0 <= col < arr.shape[1]):
            continue
        yc = GAEZ.get(f"yc_{code}")
        if yc is None or yc[row, col] < 0:
            continue
        y = int(yc[row, col])
        out[code] = {"code": code, "name": meta["name"], "t_ha_dw": round(y / 1000, 1), "suitable": y > 0, "water": meta["water"]}
    return out


# ------------------------------------------------------------------ prices
def price_stats(mandi_name: str | None) -> dict | None:
    """Typical / bad / good-year price (Rs/q) in Punjab: official monthly state averages where available."""
    o = official().get(mandi_name or "")
    if o and len(o.get("monthly", {})) >= 12:
        by_year: dict[int, list] = {}
        for ym, v in o["monthly"].items():
            by_year.setdefault(int(ym[:4]), []).append(v)
        ys = {y: float(np.median(v)) for y, v in by_year.items() if len(v) >= 3}
        if ys:
            last = max(ys)
            recent = [ys[y] for y in ys if y >= last - 5]
            typical = float(np.median([ys[y] for y in ys if y >= last - 2]))
            return {"typical": round(typical), "low": round(min(recent)), "high": round(max(recent)),
                    "years": f"{min(y for y in ys if y >= last - 5)}–{last}", "series": {str(y): round(ys[y]) for y in sorted(ys)},
                    "months": len(o["monthly"]), "state": o.get("state"), "commodity": o.get("portal_name") or mandi_name,
                    "official": True, "source": o.get("source")}
    h = prices().get(mandi_name or "")
    if not h or not h.get("yearly_median"):
        return None
    ys = {int(k): v for k, v in h["yearly_median"].items()}
    last = max(ys)
    recent = [ys[y] for y in sorted(ys) if y >= last - 5]
    typical = float(np.median([ys[y] for y in sorted(ys) if y >= last - 2]))
    return {"typical": round(typical), "low": round(min(recent)), "high": round(max(recent)),
            "years": f"{min(y for y in ys if y >= last - 5)}–{last}", "series": {str(y): ys[y] for y in sorted(ys)},
            "markets": h.get("markets"), "sampled": h.get("sampled"), "archive": h.get("archive_records"),
            "state": h.get("state"), "commodity": mandi_name}


# ------------------------------------------------------------------ options for one season
def _district_yield(spec: dict, district: str | None) -> tuple[float | None, str | None]:
    import difflib
    table = spec.get("yield_district_q_ha") or {}
    if district and table:
        d = (district or "").replace(" District", "")
        hit = difflib.get_close_matches(d, list(table), n=1, cutoff=0.7)
        if hit:
            return table[hit[0]], f"{spec['yield_ref']}, {hit[0]}"
    if spec.get("yield_q_ha"):
        return spec["yield_q_ha"], spec["yield_ref"]
    return None, None


def season_options(rec: dict, season: str, tw: dict, gz: dict, place: dict, irrigation_mm_base: float | None = None,
                   et0=None, rain=None, today=None) -> dict:
    plan = ALT["plan"][season]
    by_id = {i["id"]: i for i in rec["ranked"]}
    base = by_id[plan["base"]]
    acre = 1 / 2.471
    base_cost = base["econ"]["cost_acre"]
    msp = base["econ"]["msp"]
    base_row = {
        "id": base["id"], "name": base["name"], "pa": base["pa"], "hi": base["hi"], "emoji": base["emoji"], "color": base["color"],
        "yield_q_acre": base["yield_q_acre"], "yield_lo_q_acre": base["yield_lo_q_acre"],
        "price": {"typical": msp, "low": msp, "high": msp, "msp": True,
                  "mandi": price_stats(ALT["mandi"].get(base["id"]))},
        "cost_acre": base_cost,
        "profit_acre": round(base["yield_q_acre"] * msp - base_cost),
        "profit_low_acre": round(base["yield_lo_q_acre"] * msp - base_cost),
        "irrigation_mm": base["water"]["irrigation_mm"], "months": base["months"],
        "gaez": gz.get(ALT["gaez"].get(base["id"]) or ""), "twins": twin_support(tw, ALT["apy"].get(base["id"])),
    }
    opts = []
    for oid in plan["options"]:
        if oid in EXTRA:
            spec = EXTRA[oid]
            y_q_ha, y_src = _district_yield(spec, place.get("district"))
            ts = twin_support(tw, spec.get("apy"))
            if y_q_ha is None and ts and ts["yield_t_ha"]:
                y_q_ha, y_src = ts["yield_t_ha"] * 10, f"median of {ts['n']} climate-twin districts (APY)"
            y = y_q_ha * acre if y_q_ha else None
            y_lo = y * 0.8 if y else None
            cost = round(base_cost * spec["cost_ratio"]) if spec.get("cost_ratio") else None
            cost_src = spec.get("cost_ref")
            sp = P.sow_plan(oid, today, season, spec)
            w = P.water_need(oid, et0, rain, sp["date"], None, spec) if et0 else None
            row = {"id": oid, "name": spec["en"], "pa": spec["pa"], "hi": spec["hi"], "emoji": spec["emoji"], "color": spec["color"],
                   "model": False, "yield_q_acre": round(y, 1) if y else None, "yield_lo_q_acre": round(y_lo, 1) if y_lo else None,
                   "yield_src": y_src, "yield_band": "bad-year yield −20% (no year-to-year series)", "cost_acre": cost, "cost_src": cost_src,
                   "irrigation_mm": w["irrigation_mm"] if w else None, "days": w["days"] if w else None,
                   "months": round(w["days"] / 30.4, 1) if w else None, "sowing": P.sow_json(sp),
                   "follow": spec.get("follow"), "kc_src": spec.get("kc_ref"),
                   "gaez": gz.get(spec.get("gaez") or ""), "twins": ts,
                   "district_area_ha": (spec.get("area_district_ha") or {}).get((y_src or "").split(", ")[-1])}
        else:
            it = by_id.get(oid)
            if not it:
                continue
            row = {"id": oid, "name": it["name"], "pa": it["pa"], "hi": it["hi"], "emoji": it["emoji"], "color": it["color"],
                   "model": True, "yield_q_acre": it["yield_q_acre"], "yield_lo_q_acre": it["yield_lo_q_acre"],
                   "yield_src": "district model (held-out 80% band)", "cost_acre": it["econ"]["cost_acre"] if it["econ"] else None,
                   "cost_src": "CACP cost of production (A2+FL)", "irrigation_mm": it["water"]["irrigation_mm"],
                   "days": it["water"]["days"], "months": it["months"], "sowing": it["sowing"], "suitability": it["suitability"],
                   "gaez": gz.get(ALT["gaez"].get(oid) or ""), "twins": twin_support(tw, ALT["apy"].get(oid)),
                   "msp": (it["econ"] or {}).get("msp")}
        ps = price_stats(EXTRA[oid]["mandi"] if oid in EXTRA else ALT["mandi"].get(oid))
        row["price"] = ps
        if ps and row["yield_q_acre"] and row["cost_acre"] is not None:
            row["profit_acre"] = round(row["yield_q_acre"] * ps["typical"] - row["cost_acre"])
            row["profit_low_acre"] = round(row["yield_lo_q_acre"] * ps["low"] - row["cost_acre"])
            row["profit_high_acre"] = round(row["yield_q_acre"] * ps["high"] - row["cost_acre"])
        elif ps and row["yield_q_acre"]:
            row["gross_acre"] = round(row["yield_q_acre"] * ps["typical"])
        row["vs_base"] = (row["profit_acre"] - base_row["profit_acre"]) if row.get("profit_acre") is not None else None
        row["water_vs_base_mm"] = (row["irrigation_mm"] - base_row["irrigation_mm"]) if row.get("irrigation_mm") is not None else None
        # evidence that this crop belongs here at all
        g, t = row.get("gaez"), row.get("twins")
        row["evidence"] = {"gaez_t_ha_dw": g["t_ha_dw"] if g else None, "twins": f"{t['n']}/{t['of']}" if t else None,
                           "model": round(row["suitability"], 2) if row.get("suitability") is not None else None}
        opts.append(row)
    has = [o for o in opts if o.get("profit_acre") is not None]
    rest = [o for o in opts if o.get("profit_acre") is None]
    has.sort(key=lambda o: -(o["profit_acre"] / max(o["months"] or 1, 1)))
    return {"season": season, "base": base_row, "options": has + rest}


@cached(ttl=3600)
def build(lat: float, lon: float, state: str | None, irrigation: str, objective: str, place_key: str,
          et0: tuple, rain: tuple, temp: tuple, prices_version: float | None = None) -> dict:
    place = json.loads(place_key)
    clim, soil = P.power_climatology(lat, lon), P.soil_1km(lat, lon)
    tw = twins(clim, soil, P.IRRIGATION_RATIO[irrigation])
    gz = gaez_point(lat, lon)
    today = dt.date.today()
    out = {"twins": tw, "gaez": sorted(gz.values(), key=lambda g: -g["t_ha_dw"]), "seasons": {},
           "sources": {"twins": "NASA POWER + SoilGrids + ICRISAT irrigation; crop mix and yields: Govt. of India APY 2012-23",
                       "gaez": GMETA.get("source"), "prices": "Agmarknet via data.gov.in (variety-wise daily prices), Punjab mandis, sampled",
                       "costs": "CACP (MSP crops); PAU district-wise cost of cultivation survey 2015-16 (ratios)"}}
    # compare crops for the next full season (on-time sowing for everyone), not today's late-sowing situation
    anchors = {"Rabi": (9, 1), "Kharif": (5, 1)}
    for season, (m, d) in anchors.items():
        anchor = dt.date(today.year, m, d)
        if anchor <= today:
            anchor = dt.date(today.year + 1, m, d)
        rec = P.plan(lat, lon, state, season, irrigation, objective, list(et0), list(rain), None, list(temp),
                     with_why=False, today=anchor)
        out["seasons"][season] = {**season_options(rec, season, tw, gz, place, et0=list(et0), rain=list(rain), today=anchor),
                                  "planning_from": anchor.isoformat()}
    return out
