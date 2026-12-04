"""
Reproducibly download every public input the AgriSense district model is trained on.

    python agrisense/ml/fetch_data.py apy        # Govt. of India APY district statistics, 1997-2023
    python agrisense/ml/fetch_data.py icrisat    # ICRISAT district panel (irrigation, fertiliser), 1990-2015
    python agrisense/ml/fetch_data.py geocode    # district centroids via OpenStreetMap Nominatim (~13 min)
    python agrisense/ml/fetch_data.py climate    # NASA POWER 30-yr monthly climatology per district
    python agrisense/ml/fetch_data.py soil       # ISRIC SoilGrids 2.0 (1 km aggregated COGs) per district
    python agrisense/ml/fetch_data.py shc        # Soil Health Card village results (stream 1.1 GB, keep Punjab)
    python agrisense/ml/fetch_data.py shc_geo    # locate SHC villages (Open-Meteo / Nominatim, checked vs district)
    python agrisense/ml/fetch_data.py irrigation # per-district irrigated share (ICRISAT) for form auto-fill
    python agrisense/ml/fetch_data.py climate_years    # NASA POWER monthly weather per district, 1997-2024
    python agrisense/ml/fetch_data.py climate_daily    # NASA POWER daily Tmax/Tmin -> hot-day / frost counts
    python agrisense/ml/fetch_data.py punjab_boundary  # Punjab outline used to geo-lock the app
    python agrisense/ml/fetch_data.py all

Raw downloads land in agrisense/data/raw (git-ignored); per-district features in agrisense/data/features.
Everything is cached, so re-running only fetches what is missing.
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
FEAT = ROOT / "data" / "features"
RAW.mkdir(parents=True, exist_ok=True)
FEAT.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "AgriSense/2.0 academic crop advisory prototype"}

SOURCES = {
    "boundaries": ("https://raw.githubusercontent.com/geohacker/india/master/district/india_district.geojson",
                   RAW / "gadm_india_districts.geojson"),
    "apy": ("https://ckandev.indiadataportal.com/dataset/f2bbc28c-6c7c-462b-9064-ea4c4213d466/resource/"
            "f980409d-49a2-42ae-9eb0-182365005c04/download/crop-wise-area-production-yield.csv",
            RAW / "apy_district_1997_2023.csv"),
    "shc": ("https://ckandev.indiadataportal.com/dataset/9f3010cc-1d5b-48ec-83f0-62d78238523c/resource/"
            "024cf507-4281-4c89-a40e-37b5add3a4df/download/soil-nutrient-analysis.csv",
            FEAT / "shc_punjab_2023_2025.csv"),
    "icrisat": ("https://data.mendeley.com/public-files/datasets/ywp3y5j9vv/files/"
                "e3dfd63e-abf7-4417-9331-27c574e035b9/file_downloaded",
                RAW / "icrisat_district_panel_1990_2015.xls"),
}


def download(key: str):
    url, dest = SOURCES[key]
    if dest.exists():
        print(f"{key}: cached {dest.name}")
        return
    print(f"{key}: downloading …")
    with httpx.stream("GET", url, follow_redirects=True, timeout=600, headers=UA) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_bytes():
                f.write(chunk)
    print(f"{key}: {dest.stat().st_size / 1e6:.1f} MB")


def districts() -> pd.DataFrame:
    df = pd.read_csv(SOURCES["apy"][1], usecols=["state_name", "district_name", "district_code"])
    return df.drop_duplicates(["state_name", "district_name"]).reset_index(drop=True)


def _load(path: Path) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def _norm(x: str | None) -> str:
    import unicodedata
    x = unicodedata.normalize("NFKD", x or "").encode("ascii", "ignore").decode()
    return "".join(ch for ch in x.lower() if ch.isalpha())


STATE_ALIASES = {"odisha": ["orissa"], "jammuandkashmir": ["jammuandkashmir", "ladakh"], "telangana": ["andhrapradesh"],
                 "dadraandnagarhavelianddamananddiu": ["dadraandnagarhaveli", "damananddiu"]}


def _openmeteo_geocode(district: str, state: str) -> dict | None:
    """Open-Meteo geocoder (GeoNames); keep only hits inside the right state, prefer the district seat."""
    try:
        res = httpx.get("https://geocoding-api.open-meteo.com/v1/search",
                        params={"name": district, "count": 20, "countryCode": "IN"}, timeout=20).json().get("results", [])
    except Exception:
        return None
    states = {_norm(state), *STATE_ALIASES.get(_norm(state), [])}
    d = _norm(district.split("(")[0])
    # strict: right state AND the hit's district (admin2) must match the district name
    hits = [r for r in res if _norm(r.get("admin1")) in states
            and (d in _norm(r.get("admin2")) or _norm(r.get("admin2")) in d) and _norm(r.get("admin2"))]
    if not hits:
        return None
    hits.sort(key=lambda r: (r.get("feature_code") not in ("PPLA2", "PPLA", "PPLC", "ADM2"), -(r.get("population") or 0)))
    h = hits[0]
    return {"lat": h["latitude"], "lon": h["longitude"], "match": f"{h['name']}, {h.get('admin2')}, {h.get('admin1')}",
            "query": f"open-meteo:{district}"}


def _nominatim(district: str, state: str) -> dict | None:
    for q in (f"{district} district, {state}, India", f"{district}, {state}, India"):
        try:
            res = httpx.get("https://nominatim.openstreetmap.org/search",
                            params={"q": q, "format": "json", "limit": 8, "countrycodes": "in"},
                            headers=UA, timeout=20).json()
        except Exception:
            res = []
        time.sleep(1.1)  # Nominatim usage policy: max 1 request / second
        # only administrative areas or settlements, never roads/buildings named after the district
        res = [r for r in res if r.get("class") in ("boundary", "place")]
        if res:
            return {"lat": float(res[0]["lat"]), "lon": float(res[0]["lon"]), "match": res[0]["display_name"],
                    "query": q, "class": res[0].get("class")}
    return None


REVALIDATE_OM = False


def geocode():
    out_path = FEAT / "district_centroids.json"
    cache = _load(out_path)
    todo = [(r.state_name, r.district_name) for r in districts().itertuples()
            if not cache.get(f"{r.state_name}|{r.district_name}")
            or (cache[f"{r.state_name}|{r.district_name}"]["query"].startswith("open-meteo:") and REVALIDATE_OM)
            or ("class" not in cache[f"{r.state_name}|{r.district_name}"]
                and not cache[f"{r.state_name}|{r.district_name}"]["query"].startswith(("open-meteo:", "manual")))]
    for st, di in todo:
        cache.pop(f"{st}|{di}", None)
    print(f"geocode: {len(cache)} cached, {len(todo)} to fetch (Open-Meteo first)")
    with ThreadPoolExecutor(max_workers=6) as pool:
        for (st, di), hit in zip(todo, pool.map(lambda t: _openmeteo_geocode(t[1], t[0]), todo)):
            cache[f"{st}|{di}"] = hit
    out_path.write_text(json.dumps(cache, indent=1))
    misses = [(st, di) for st, di in todo if not cache[f"{st}|{di}"]]
    print(f"geocode: {len(misses)} misses -> Nominatim", flush=True)
    for i, (st, di) in enumerate(misses):
        cache[f"{st}|{di}"] = _nominatim(di, st)
        if i % 20 == 0:
            out_path.write_text(json.dumps(cache, indent=1))
            print(f"  {i + 1}/{len(misses)}", flush=True)
    for k, v in MANUAL.items():  # districts no geocoder resolves (official HQ coordinates)
        if not cache.get(k):
            cache[k] = v
    out_path.write_text(json.dumps(cache, indent=1))
    print(f"geocode: {sum(1 for v in cache.values() if v)}/{len(cache)} located")


MANUAL = {
    "Punjab|Shahid Bhagat Singh Nagar": {"lat": 31.125, "lon": 76.116, "match": "Nawanshahr (district HQ)", "query": "manual"},
    "Punjab|Rupnagar": {"lat": 30.966, "lon": 76.533, "match": "Rupnagar (district HQ)", "query": "manual"},
}


STATE_GADM = {"odisha": "orissa", "uttarakhand": "uttaranchal", "telangana": "andhrapradesh",
              "ladakh": "jammuandkashmir", "dadraandnagarhavelianddamananddiu": "dadraandnagarhaveli"}
NAME_ALIASES = {"ferozepur": "firozpur", "srimuktsarsahib": "muktsar", "shahidbhagatsinghnagar": "nawanshehar",
                "sasnagar": "sahibzadaajitsinghnagar", "kachchh": "kachchh", "shivamogga": "shimoga",
                "belagavi": "belgaum", "kalaburagi": "gulbarga", "ballari": "bellary", "mysuru": "mysore",
                "tumakuru": "tumkur", "vijayapura": "bijapur", "bengaluruurban": "bangaloreurban",
                "bengalururural": "bangalorerural", "prayagraj": "allahabad", "ayodhya": "faizabad",
                "gurugram": "gurgaon", "nuh": "mewat"}


def centroids():
    """Authoritative-first district locations: polygon centroid when the district exists in the
    boundary file; otherwise a geocoded point that must fall inside the correct state's boundary."""
    import difflib

    import geopandas as gpd
    g = gpd.read_file(SOURCES["boundaries"][1])
    g["geometry"] = g.geometry.buffer(0).simplify(0.01)  # ~1 km tolerance is plenty for centroids/containment
    g["st"] = g["NAME_1"].map(_norm)
    g["di"] = g["NAME_2"].map(_norm)
    states = {st: grp.union_all() for st, grp in g.groupby("st")}
    geo = _load(FEAT / "district_centroids.json")
    out, stats = {}, {"polygon": 0, "geocode_in_state": 0, "dropped": 0}
    for r in districts().itertuples():
        key = f"{r.state_name}|{r.district_name}"
        st = STATE_GADM.get(_norm(r.state_name), _norm(r.state_name))
        di = _norm(r.district_name.split("(")[0])
        di = NAME_ALIASES.get(di, di)
        cand = g[g.st == st]
        hit = cand[cand.di == di]
        if hit.empty and len(cand):
            close = difflib.get_close_matches(di, list(cand.di), n=1, cutoff=0.82)
            hit = cand[cand.di == close[0]] if close else hit
        if not hit.empty:
            c = hit.geometry.iloc[0].representative_point()
            out[key] = {"lat": c.y, "lon": c.x, "source": "polygon", "match": f"{hit.NAME_2.iloc[0]}, {hit.NAME_1.iloc[0]}"}
            stats["polygon"] += 1
            continue
        v = geo.get(key)
        if v and st in states:
            from shapely.geometry import Point
            if states[st].buffer(0.05).contains(Point(v["lon"], v["lat"])):
                out[key] = {**v, "source": "geocode_in_state"}
                stats["geocode_in_state"] += 1
                continue
        out[key] = None
        stats["dropped"] += 1
    (FEAT / "district_locations.json").write_text(json.dumps(out, indent=1))
    print("centroids:", stats)


POWER_PARAMS = "T2M,T2M_MAX,T2M_MIN,PRECTOTCORR,RH2M,ALLSKY_SFC_SW_DWN"


def power_climatology(lat: float, lon: float) -> dict:
    r = httpx.get("https://power.larc.nasa.gov/api/temporal/climatology/point", params={
        "parameters": POWER_PARAMS, "community": "AG", "longitude": round(lon, 4),
        "latitude": round(lat, 4), "format": "JSON"}, timeout=60, headers=UA)
    r.raise_for_status()
    return r.json()["properties"]["parameter"]


def climate():
    out_path = FEAT / "district_climate.json"
    cache = _load(out_path)
    cents = _load(FEAT / "district_locations.json")
    todo = [(k, v) for k, v in cents.items() if v and k not in cache]
    print(f"climate: {len(cache)} cached, {len(todo)} to fetch")

    def job(item):
        k, v = item
        for attempt in range(3):
            try:
                return k, power_climatology(v["lat"], v["lon"])
            except Exception:
                time.sleep(2 + attempt * 3)
        return k, None

    with ThreadPoolExecutor(max_workers=4) as pool:
        for i, (k, val) in enumerate(pool.map(job, todo)):
            cache[k] = val
            if i % 25 == 0:
                out_path.write_text(json.dumps(cache))
                print(f"  {i + 1}/{len(todo)}", flush=True)
    out_path.write_text(json.dumps(cache))


SOIL_LAYERS = {  # property -> (d_factor, depths averaged)
    "phh2o": 10, "soc": 10, "nitrogen": 100, "clay": 10, "sand": 10, "silt": 10, "cec": 10, "bdod": 100,
}
SOIL_DEPTHS = ["0-5cm", "5-15cm", "15-30cm"]


def soil():
    """Sample SoilGrids 1 km aggregated COGs at every district centroid (fast: one ranged read per point)."""
    os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
    import rasterio
    out_path = FEAT / "district_soil.json"
    cache = _load(out_path)
    cents = {k: v for k, v in _load(FEAT / "district_locations.json").items() if v}
    pts = [(k, v["lon"], v["lat"]) for k, v in cents.items() if k not in cache]
    print(f"soil: {len(cache)} cached, {len(pts)} to fetch")
    if not pts:
        return
    from pyproj import Transformer
    vals = {k: {} for k, _, _ in pts}
    for prop, d in SOIL_LAYERS.items():
        for depth in SOIL_DEPTHS:
            url = (f"/vsicurl/https://files.isric.org/soilgrids/latest/data_aggregated/1000m/{prop}/"
                   f"{prop}_{depth}_mean_1000.tif")
            with rasterio.open(url) as src:
                tr = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)
                xy = [tr.transform(lon, lat) for _, lon, lat in pts]
                for (k, _, _), v in zip(pts, src.sample(xy)):
                    x = float(v[0])
                    if x != src.nodata and x > 0:
                        vals[k].setdefault(prop, []).append(x / d)
            print(f"  {prop} {depth} done", flush=True)
    for k, props in vals.items():
        cache[k] = {p: sum(xs) / len(xs) for p, xs in props.items()} or None
    out_path.write_text(json.dumps(cache, indent=1))


# ------------------------------------------------------------------ Soil Health Card
def shc(state: str = "Punjab"):
    """Stream the national SHC nutrient file (~1.1 GB) and keep one state's rows."""
    url, dest = SOURCES["shc"]
    if dest.exists():
        print(f"shc: cached {dest.name}")
        return
    print("shc: streaming national file, keeping", state)
    kept = 0
    with httpx.stream("GET", url, follow_redirects=True, timeout=3000, headers=UA) as r, open(dest, "w") as out:
        r.raise_for_status()
        header = None
        for line in r.iter_lines():
            if header is None:
                header = line
                out.write(line + "\n")
                continue
            if f",{state}," in line:
                out.write(line + "\n")
                kept += 1
    print(f"shc: kept {kept} rows")


def _km(a_lat, a_lon, b_lat, b_lon):
    import math
    dy = (a_lat - b_lat) * 111.0
    dx = (a_lon - b_lon) * 111.0 * math.cos(math.radians((a_lat + b_lat) / 2))
    return (dx * dx + dy * dy) ** 0.5


def shc_geo(state: str = "Punjab", max_km: float = 45.0):
    """Locate every SHC village. A hit counts only if it lies in the state and within max_km of its
    district's location; otherwise the village stays unlocated (it then only counts at district level)."""
    import re
    df = pd.read_csv(SOURCES["shc"][1], usecols=["district_name", "block_name", "village_name", "village_code"])
    vill = df.drop_duplicates("village_code")
    locs = _load(FEAT / "district_locations.json")
    out_path = FEAT / "shc_village_locations.json"
    cache = _load(out_path)
    todo = [r for r in vill.itertuples() if str(r.village_code) not in cache]
    print(f"shc_geo: {len(vill)} villages, {len(todo)} to locate")

    def clean(name):
        return re.sub(r"\s*\(.*?\)\s*", " ", str(name)).strip()

    def anchor(d):
        for k, v in locs.items():
            if v and k.startswith(f"{state}|") and _norm(k.split("|")[1]) == _norm(d):
                return v
        return None

    def om(r):
        a = anchor(r.district_name)
        try:
            res = httpx.get("https://geocoding-api.open-meteo.com/v1/search",
                            params={"name": clean(r.village_name), "count": 20, "countryCode": "IN"},
                            timeout=20).json().get("results", [])
        except Exception:
            return None
        hits = [h for h in res if _norm(h.get("admin1")) == _norm(state)]
        if a:
            hits = [h for h in hits if _km(h["latitude"], h["longitude"], a["lat"], a["lon"]) <= max_km]
            hits.sort(key=lambda h: _km(h["latitude"], h["longitude"], a["lat"], a["lon"]))
        if not hits:
            return None
        h = hits[0]
        return {"lat": h["latitude"], "lon": h["longitude"], "src": "open-meteo"}

    with ThreadPoolExecutor(max_workers=6) as pool:
        for r, hit in zip(todo, pool.map(om, todo)):
            cache[str(r.village_code)] = hit
    out_path.write_text(json.dumps(cache))
    misses = [r for r in todo if not cache[str(r.village_code)]]
    print(f"shc_geo: {len(todo) - len(misses)} via Open-Meteo, {len(misses)} -> Nominatim", flush=True)
    for i, r in enumerate(misses):
        a = anchor(r.district_name)
        hit = None
        try:
            res = httpx.get("https://nominatim.openstreetmap.org/search",
                            params={"q": f"{clean(r.village_name)}, {r.district_name}, {state}, India", "format": "json",
                                    "limit": 5, "countrycodes": "in"}, headers=UA, timeout=20).json()
        except Exception:
            res = []
        time.sleep(1.1)
        for h in res:
            if h.get("class") not in ("place", "boundary"):
                continue
            lat, lon = float(h["lat"]), float(h["lon"])
            if a and _km(lat, lon, a["lat"], a["lon"]) > max_km:
                continue
            hit = {"lat": lat, "lon": lon, "src": "nominatim"}
            break
        cache[str(r.village_code)] = hit
        if i % 25 == 0:
            out_path.write_text(json.dumps(cache))
            print(f"  {i + 1}/{len(misses)}", flush=True)
    out_path.write_text(json.dumps(cache))
    print(f"shc_geo: {sum(1 for v in cache.values() if v)}/{len(cache)} villages located")


def climate_years(first: int = 1997, last: int = 2024):
    """NASA POWER monthly weather for every district and year (for the weather -> yield-anomaly model).
    Saved compactly: {key: {param: {"YYYYMM": value}}} in data/raw/district_climate_monthly.json."""
    locs = _load(FEAT / "district_locations.json")
    out_path = RAW / "district_climate_monthly.json"
    cache = _load(out_path)
    todo = [(k, v) for k, v in locs.items() if v and k not in cache]

    def job(item):
        key, loc = item
        for attempt in range(4):
            try:
                r = httpx.get("https://power.larc.nasa.gov/api/temporal/monthly/point", params={
                    "parameters": POWER_PARAMS, "community": "AG", "longitude": round(loc["lon"], 4),
                    "latitude": round(loc["lat"], 4), "start": first, "end": last, "format": "JSON"}, timeout=90)
                r.raise_for_status()
                par = r.json()["properties"]["parameter"]
                return key, {p: {ym: v for ym, v in vals.items() if not ym.endswith("13") and v not in (-999, None)}
                             for p, vals in par.items()}
            except Exception:
                time.sleep(5 * (attempt + 1))
        return key, None

    with ThreadPoolExecutor(6) as pool:
        for i, (key, val) in enumerate(pool.map(job, todo)):
            if val:
                cache[key] = val
            if (i + 1) % 50 == 0:
                out_path.write_text(json.dumps(cache))
                print(f"  {i + 1}/{len(todo)}", flush=True)
    out_path.write_text(json.dumps(cache))
    print(f"climate_years: {len(cache)}/{len(locs)} districts")


QUANTILES = [i / 20 for i in range(21)]  # 0, 5, …, 100 % of daily Tmax / Tmin per calendar month


def climate_daily(first: str = "19970101", last: str = "20231231"):
    """NASA POWER daily Tmax/Tmin per district, reduced to (a) monthly counts of hot days (>=35 and >=40 C) and
    frost nights (<=2 C) for every year, and (b) each calendar month's daily-temperature quantiles.
    (a) trains the weather -> yield model; (b) lets a monthly forecast anomaly be turned into expected hot days.
    Writes data/raw/district_extremes.json and data/features/district_daily_quantiles.json."""
    import numpy as np
    locs = _load(FEAT / "district_locations.json")
    ext_path, q_path = RAW / "district_extremes.json", FEAT / "district_daily_quantiles.json"
    ext, qs = _load(ext_path), _load(q_path)
    todo = [(k, v) for k, v in locs.items() if v and k not in ext]

    def job(item):
        key, loc = item
        for attempt in range(4):
            try:
                r = httpx.get("https://power.larc.nasa.gov/api/temporal/daily/point", params={
                    "parameters": "T2M_MAX,T2M_MIN", "community": "AG", "longitude": round(loc["lon"], 4),
                    "latitude": round(loc["lat"], 4), "start": first, "end": last, "format": "JSON"}, timeout=120)
                r.raise_for_status()
                par = r.json()["properties"]["parameter"]
                break
            except Exception:
                time.sleep(5 * (attempt + 1))
        else:
            return key, None, None
        counts, by_month = {}, {m: {"tx": [], "tn": []} for m in range(1, 13)}
        for d, tx in par["T2M_MAX"].items():
            tn = par["T2M_MIN"].get(d)
            if tx in (-999, None) or tn in (-999, None):
                continue
            ym = d[:6]
            c = counts.setdefault(ym, [0, 0, 0])
            c[0] += tx >= 35
            c[1] += tx >= 40
            c[2] += tn <= 2
            by_month[int(d[4:6])]["tx"].append(tx)
            by_month[int(d[4:6])]["tn"].append(tn)
        quant = {str(m): {"tx": [round(float(v), 2) for v in np.quantile(b["tx"], QUANTILES)],
                          "tn": [round(float(v), 2) for v in np.quantile(b["tn"], QUANTILES)]} for m, b in by_month.items()}
        return key, counts, quant

    with ThreadPoolExecutor(6) as pool:
        for i, (key, counts, quant) in enumerate(pool.map(job, todo)):
            if counts:
                ext[key], qs[key] = counts, quant
            if (i + 1) % 50 == 0:
                ext_path.write_text(json.dumps(ext))
                q_path.write_text(json.dumps(qs))
                print(f"  {i + 1}/{len(todo)}", flush=True)
    ext_path.write_text(json.dumps(ext))
    q_path.write_text(json.dumps(qs))
    print(f"climate_daily: {len(ext)}/{len(locs)} districts")


def punjab_boundary():
    """Punjab state outline (union of GADM districts, ~1 km simplification): the app only serves fields inside it."""
    import geopandas as gpd
    g = gpd.read_file(SOURCES["boundaries"][1])
    shape = g[g.NAME_1 == "Punjab"].geometry.union_all().simplify(0.01).buffer(0.01)
    (FEAT / "punjab_boundary.geojson").write_text(json.dumps(
        {"type": "Feature", "properties": {"name": "Punjab", "source": "GADM 2.8 district boundaries"},
         "geometry": json.loads(gpd.GeoSeries([shape]).to_json())["features"][0]["geometry"]}))
    print("punjab_boundary:", [round(v, 3) for v in shape.bounds])


def soil_punjab():
    """SoilGrids 2.0 (1 km, 0-30 cm) clipped to Punjab, saved locally so a field's soil is read from disk instead of
    24 remote reads at analysis time. Same rasters, pixels and nodata rule as the live lookup."""
    import numpy as np
    import rasterio
    from rasterio.warp import transform_bounds
    from rasterio.windows import from_bounds
    os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
    b = json.loads((FEAT / "punjab_boundary.geojson").read_text())
    import shapely.geometry
    lon0, lat0, lon1, lat1 = shapely.geometry.shape(b["geometry"]).bounds
    props = ["phh2o", "soc", "nitrogen", "clay", "sand", "silt", "cec", "bdod"]
    depths = ["0-5cm", "5-15cm", "15-30cm"]
    out, meta = {}, {}

    def read(job):
        prop, depth = job
        url = (f"/vsicurl/https://files.isric.org/soilgrids/latest/data_aggregated/1000m/{prop}/"
               f"{prop}_{depth}_mean_1000.tif")
        for attempt in range(4):
            try:
                with rasterio.open(url) as src:
                    bb = transform_bounds("EPSG:4326", src.crs, lon0 - 0.1, lat0 - 0.1, lon1 + 0.1, lat1 + 0.1, densify_pts=50)
                    win = from_bounds(*bb, transform=src.transform).round_offsets().round_lengths()
                    arr = src.read(1, window=win)
                    return prop, depth, arr, src.window_transform(win), src.crs.to_wkt(), src.nodata
            except Exception as e:
                print("  retry", prop, depth, e)
                time.sleep(3 * (attempt + 1))
        raise RuntimeError(f"SoilGrids {prop} {depth} could not be read")

    with ThreadPoolExecutor(max_workers=8) as pool:
        for prop, depth, arr, tr, crs, nodata in pool.map(read, [(p, d) for p in props for d in depths]):
            out[f"{prop}|{depth}"] = arr
            meta = {"transform": list(tr)[:6], "crs": crs, "nodata": nodata, "shape": list(arr.shape)}
    shapes = {v.shape for v in out.values()}
    assert len(shapes) == 1, shapes
    np.savez_compressed(FEAT / "soilgrids_punjab_1km.npz", **out)
    (FEAT / "soilgrids_punjab_1km.json").write_text(json.dumps({**meta, "source": "ISRIC SoilGrids 2.0, 1 km mean, "
                                                                "clipped to Punjab", "fetched": time.strftime("%Y-%m-%d")}))
    print("soil_punjab:", meta["shape"], "pixels x", len(out), "layers")


def irrigation():
    """District centroid + irrigated share of cropped area (ICRISAT 2005-15), used to pre-fill the farmer's water source."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import train_district as TD
    table = TD.irrigation_ratio()
    locs = _load(FEAT / "district_locations.json")
    out = {}
    for key, loc in locs.items():
        r = TD.match_irrigation(key, table)
        if loc and r is not None:
            out[key] = {"lat": round(loc["lat"], 4), "lon": round(loc["lon"], 4), "irrigation": round(float(r), 3)}
    (FEAT / "district_irrigation.json").write_text(json.dumps(out))
    print(f"irrigation: {len(out)}/{len(locs)} districts")


if __name__ == "__main__":
    steps = sys.argv[1:] or ["all"]
    if "all" in steps:
        steps = ["apy", "icrisat", "boundaries", "geocode", "centroids", "climate", "soil", "shc", "shc_geo", "irrigation", "punjab_boundary", "soil_punjab"]
    for s in steps:
        {"apy": lambda: download("apy"), "icrisat": lambda: download("icrisat"),
         "boundaries": lambda: download("boundaries"), "geocode": geocode, "centroids": centroids,
         "climate": climate, "soil": soil, "shc": shc, "shc_geo": shc_geo, "irrigation": irrigation, "punjab_boundary": punjab_boundary, "soil_punjab": soil_punjab, "climate_years": climate_years, "climate_daily": climate_daily}[s]()
