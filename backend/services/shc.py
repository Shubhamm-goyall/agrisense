"""
Soil Health Card (SHC) results near a field.

Source: Ministry of Agriculture & Farmers Welfare, Soil Health Card Scheme — village-wise counts of
laboratory-tested samples per nutrient class (2023-24, 2024-25), via India Data Portal (ODC-BY).
The data has no individual readings or GPS points, so we report the share of tested samples in each
class for: the farmer's own village (name match) -> villages within a few km -> the district.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
CSV = ROOT / "data" / "features" / "shc_punjab_2023_2025.csv"
LOC = ROOT / "data" / "features" / "shc_village_locations.json"

# nutrient -> (display order, the class(es) that signal a problem, all classes in order)
NUTRIENTS = {
    "Nitrogen": ("N", ["Low"], ["Low", "Medium", "High"]),
    "Phosphorus": ("P", ["Low"], ["Low", "Medium", "High"]),
    "Potassium": ("K", ["Low"], ["Low", "Medium", "High"]),
    "Organic Carbon": ("OC", ["Low"], ["Low", "Medium", "High"]),
    "Soil Ph": ("pH", ["Acidic", "Alkaline"], ["Acidic", "Neutral", "Alkaline"]),
    "Electrical Conductivity": ("EC", ["Saline"], ["Non Saline", "Saline"]),
    "Sulphur": ("S", ["Deficient"], ["Deficient", "Sufficient"]),
    "Zinc": ("Zn", ["Deficient"], ["Deficient", "Sufficient"]),
    "Iron": ("Fe", ["Deficient"], ["Deficient", "Sufficient"]),
    "Manganese": ("Mn", ["Deficient"], ["Deficient", "Sufficient"]),
    "Copper": ("Cu", ["Deficient"], ["Deficient", "Sufficient"]),
    "Boron": ("B", ["Deficient"], ["Deficient", "Sufficient"]),
}
MIN_SAMPLES = 10        # below this a nutrient is shown but never flagged
CONCERN_SHARE = 0.40    # flag when >= 40% of tested samples are in the problem class
DISTRICT_ALIASES = {"firozpur": "ferozepur", "muktsar": "srimuktsarsahib", "nawanshahr": "shahidbhagatsinghnagar",
                    "mohali": "sasnagar", "sahibzadaajitsinghnagar": "sasnagar", "ropar": "rupnagar"}


def _norm(x) -> str:
    x = unicodedata.normalize("NFKD", str(x or "")).encode("ascii", "ignore").decode()
    x = re.sub(r"\(.*?\)", " ", x)
    return "".join(ch for ch in x.lower() if ch.isalpha())


def _load():
    if not CSV.exists():
        return None, {}, {}
    df = pd.read_csv(CSV)
    df = df[df.nutrient_name.isin(NUTRIENTS)]
    villages = {}
    for (code, d, b, v), g in df.groupby(["village_code", "district_name", "block_name", "village_name"]):
        counts = defaultdict(lambda: defaultdict(int))
        for r in g.itertuples():
            counts[r.nutrient_name][r.nutrient_level] += int(r.value)
        villages[str(code)] = {"code": str(code), "district": d, "block": b, "name": re.sub(r"\s*\(.*?\)", "", v).strip(),
                               "key": _norm(v), "dkey": _norm(d), "counts": counts}
    locs = json.loads(LOC.read_text()) if LOC.exists() else {}
    for code, v in villages.items():
        loc = locs.get(code)
        v["lat"], v["lon"] = (loc["lat"], loc["lon"]) if loc else (None, None)
    years = sorted(df.year.unique())
    return years, villages, {v["dkey"] for v in villages.values()}


YEARS, VILLAGES, DISTRICTS = _load()
_LOC_MTIME = LOC.stat().st_mtime if LOC.exists() else 0


def _refresh_locations():
    """Pick up newly geocoded villages without restarting the server."""
    global _LOC_MTIME
    if not LOC.exists() or LOC.stat().st_mtime == _LOC_MTIME:
        return
    try:
        locs = json.loads(LOC.read_text())
    except ValueError:  # file mid-write; try again next request
        return
    _LOC_MTIME = LOC.stat().st_mtime
    for code, v in VILLAGES.items():
        loc = locs.get(code)
        v["lat"], v["lon"] = (loc["lat"], loc["lon"]) if loc else (None, None)


def _km(a_lat, a_lon, b_lat, b_lon) -> float:
    dy = (a_lat - b_lat) * 111.0
    dx = (a_lon - b_lon) * 111.0 * math.cos(math.radians((a_lat + b_lat) / 2))
    return math.hypot(dx, dy)


def _summarise(vs: list[dict]) -> list[dict]:
    total = defaultdict(lambda: defaultdict(int))
    for v in vs:
        for nut, lv in v["counts"].items():
            for k, c in lv.items():
                total[nut][k] += c
    out = []
    for nut, (key, bad, order) in NUTRIENTS.items():
        lv = total.get(nut, {})
        n = sum(lv.values())
        if n == 0:
            continue
        shares = {k: lv.get(k, 0) / n for k in order}
        bad_share = sum(shares.get(k, 0) for k in bad)
        out.append({"key": key, "name": nut, "n": n, "shares": shares, "bad": bad, "bad_share": round(bad_share, 3),
                    "concern": n >= MIN_SAMPLES and bad_share >= CONCERN_SHARE})
    return out


def lookup(lat: float, lon: float, place: dict) -> dict | None:
    if not VILLAGES:
        return None
    _refresh_locations()
    dkey = _norm((place.get("district") or "").replace(" District", ""))
    dkey = DISTRICT_ALIASES.get(dkey, dkey)

    # 1. the farmer's own village, matched by name within the district
    vkey = _norm(place.get("village"))
    own = [v for v in VILLAGES.values() if vkey and v["key"] == vkey and (not dkey or v["dkey"] == dkey)]
    if own and sum(sum(c.values()) for c in own[0]["counts"].values()) > 0:
        level, chosen = "village", own
        label = own[0]["name"]
    else:
        # 2. tested villages near the field, widening the radius until there is enough evidence
        located = [(v, _km(lat, lon, v["lat"], v["lon"])) for v in VILLAGES.values() if v["lat"] is not None]
        located.sort(key=lambda t: t[1])
        chosen, level, label = [], None, None
        for radius in (5, 8, 12, 20):
            near = [(v, d) for v, d in located if d <= radius]
            samples = sum(sum(v["counts"].get("Organic Carbon", {}).values()) for v, _ in near)
            if len(near) >= 2 and samples >= 60:
                chosen = [v for v, _ in near]
                level, label = "nearby", f"{radius} km"
                dist = {v["code"]: d for v, d in near}
                break
        if not chosen:
            # 3. district
            chosen = [v for v in VILLAGES.values() if v["dkey"] == dkey]
            if not chosen:
                return None
            level, label = "district", chosen[0]["district"]

    nutrients = _summarise(chosen)
    concerns = sorted([n for n in nutrients if n["concern"]], key=lambda n: -n["bad_share"])
    villages = [{"name": v["name"], "block": v["block"],
                 "km": round(dist[v["code"]], 1) if level == "nearby" else None} for v in chosen[:12]]
    if level == "nearby":
        villages.sort(key=lambda x: x["km"])
    return {
        "level": level, "label": label, "district": chosen[0]["district"],
        "villages": villages, "n_villages": len(chosen),
        "samples": max((n["n"] for n in nutrients), default=0),
        "years": f"{YEARS[0]} – {YEARS[-1]}" if YEARS else None,
        "nutrients": nutrients, "concerns": concerns[:4],
        "source": "Soil Health Card Scheme, Ministry of Agriculture & Farmers Welfare (village-wise lab results, via India Data Portal)",
    }
