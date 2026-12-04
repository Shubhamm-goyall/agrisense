"""
Data for "alternatives to wheat and paddy" — all real, public, reproducible. Nothing is generated.

    python agrisense/ml/build_alternatives.py twins    # district climate+soil vectors and full APY crop mix (all crops)
    python agrisense/ml/build_alternatives.py gaez     # FAO GAEZ v4 suitability + attainable yield, Punjab window, ~45 crops
    python agrisense/ml/build_alternatives.py prices   # Agmarknet mandi price history (data.gov.in), sampled, Punjab
    python agrisense/ml/build_alternatives.py all

Outputs in agrisense/data/features: district_vectors.json, district_crops.json, gaez_punjab.npz (+ .json meta),
mandi_history.json.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, FEAT = ROOT / "data" / "raw", ROOT / "data" / "features"
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]

# ---------------------------------------------------------------- climate twins
TWIN_FEATURES = ["t_ann", "t_coldest", "tmax_hottest", "rain_rabi", "rain_kharif", "rh_ann", "solar_ann",
                 "phh2o", "clay", "sand", "soc", "irrigation"]
TWIN_WEIGHTS = [1.5, 1.5, 1.0, 1.2, 1.2, 0.8, 0.6, 0.8, 0.6, 0.6, 0.4, 1.2]


def twin_vector(clim: dict, soil: dict, irrigation: float | None) -> dict:
    """Crop-independent description of a place: temperature, seasonal rain, humidity, sun, topsoil, irrigation."""
    t, tx, pr = clim["T2M"], clim["T2M_MAX"], clim["PRECTOTCORR"]
    rain = [pr[m] * d for m, d in zip(MONTHS, DAYS)]
    return {"t_ann": float(np.mean([t[m] for m in MONTHS])), "t_coldest": float(min(t[m] for m in MONTHS)),
            "tmax_hottest": float(max(tx[m] for m in MONTHS)),
            "rain_rabi": float(sum(rain[i] for i in (10, 11, 0, 1, 2))), "rain_kharif": float(sum(rain[5:9])),
            "rh_ann": float(np.mean([clim["RH2M"][m] for m in MONTHS])),
            "solar_ann": float(np.mean([clim["ALLSKY_SFC_SW_DWN"][m] for m in MONTHS])),
            **{k: soil.get(k) for k in ("phh2o", "clay", "sand", "soc")}, "irrigation": irrigation}


def twins():
    clim = json.loads((FEAT / "district_climate.json").read_text())
    soil = json.loads((FEAT / "district_soil.json").read_text())
    irr = json.loads((FEAT / "district_irrigation.json").read_text())
    rows = {k: twin_vector(c, soil.get(k) or {}, (irr.get(k) or {}).get("irrigation"))
            for k, c in clim.items() if c and soil.get(k)}
    df = pd.DataFrame(rows).T[TWIN_FEATURES].astype(float)
    df = df.fillna(df.median())
    mu, sd = df.mean(), df.std().replace(0, 1)
    (FEAT / "district_vectors.json").write_text(json.dumps({
        "features": TWIN_FEATURES, "weights": TWIN_WEIGHTS, "mean": mu.round(4).tolist(), "std": sd.round(4).tolist(),
        "districts": {k: [round(float(v), 3) for v in r] for k, r in df.iterrows()}}))

    # full APY crop mix, every crop (incl. potato, onion, garlic …), 2012-13 onwards
    apy = pd.read_csv(RAW / "apy_district_1997_2023.csv", low_memory=False)
    apy = apy[(apy.year >= "2012") & (apy.season.str.strip() != "Total") & (apy.area > 0)]
    apy["key"] = apy.state_name + "|" + apy.district_name
    gross = apy.groupby(["key", "year"]).area.sum().groupby("key").mean()
    years = apy.groupby("key").year.nunique()
    y = apy.groupby(["key", "crop_name", "year"]).agg(area=("area", "sum"), prod=("production", "sum")).reset_index()
    y["yield"] = np.where(y.area > 0, y["prod"] / y.area, np.nan)
    agg = y.groupby(["key", "crop_name"]).agg(area=("area", "sum"), yield_med=("yield", "median"),
                                             n=("year", "nunique")).reset_index()
    agg["share"] = agg.area / agg.key.map(years) / agg.key.map(gross)
    agg = agg[agg.share >= 0.003]
    out: dict[str, dict] = {}
    for r in agg.itertuples():
        out.setdefault(r.key, {})[r.crop_name] = {"share": round(float(r.share), 4), "years": int(r.n),
                                                   "yield_t_ha": None if pd.isna(r.yield_med) else round(float(r.yield_med), 3)}
    (FEAT / "district_crops.json").write_text(json.dumps(out))
    print(f"twins: {len(rows)} district vectors, {len(out)} district crop mixes")


# ---------------------------------------------------------------- FAO GAEZ v4
GAEZ = "https://s3.eu-west-1.amazonaws.com/data.gaezdev.aws.fao.org/res05/CRUTS32/Hist/8110H/"
GAEZ_CROPS = {  # code: name   (high input, 1981-2010 climate)
    "whe": "Wheat", "rcw": "Wetland rice", "mze": "Maize", "cot": "Cotton", "suc": "Sugarcane", "rsd": "Rapeseed",
    "chk": "Chickpea", "brl": "Barley", "pml": "Pearl millet", "srg": "Sorghum", "grd": "Groundnut", "soy": "Soybean",
    "sfl": "Sunflower", "pig": "Pigeonpea", "cow": "Cowpea", "pea": "Dry pea", "phb": "Phaseolus bean", "gram": None,
    "grm": "Gram (green gram)", "wpo": "White potato", "spo": "Sweet potato", "oni": "Onion", "tom": "Tomato",
    "cab": "Cabbage", "car": "Carrot", "cit": "Citrus", "ban": "Banana", "olv": "Olive", "alf": "Alfalfa", "oat": "Oat",
    "rye": "Rye", "flx": "Flax", "tob": "Tobacco", "sub": "Sugarbeet", "fml": "Foxtail millet", "bck": "Buckwheat",
}
BBOX = (73.8, 29.5, 77.0, 32.6)


def gaez():
    os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
    import rasterio
    from rasterio.windows import from_bounds

    crops = {k: v for k, v in GAEZ_CROPS.items() if v}

    def read(code):
        out = {}
        # gravity irrigation where FAO publishes it, else general irrigation, else rain-fed
        for var in ("su", "yc"):
            for ws in ("Hg", "Hi", "Hr"):
                try:
                    with rasterio.open(f"/vsicurl/{GAEZ}{var}{ws}_{code}.tif") as src:
                        w = from_bounds(*BBOX, src.transform).round_offsets().round_lengths()
                        out[var] = (src.read(1, window=w), ws, list(src.window_transform(w))[:6])
                        break
                except Exception:
                    continue
        return code, out

    with ThreadPoolExecutor(8) as pool:
        res = dict(pool.map(read, crops))
    arrays, meta = {}, {"bbox": BBOX, "crops": {}, "source": "FAO/IIASA GAEZ v4, 5 arc-min, CRU-TS 1981-2010, high input"}
    for code, r in res.items():
        if "su" not in r:
            continue
        arrays[f"su_{code}"] = r["su"][0]
        if "yc" in r:
            arrays[f"yc_{code}"] = r["yc"][0]
        meta["transform"] = r["su"][2]
        meta["crops"][code] = {"name": crops[code], "water": r["su"][1], "yield_water": r.get("yc", (None, None))[1]}
    np.savez_compressed(FEAT / "gaez_punjab.npz", **arrays)
    (FEAT / "gaez_punjab.json").write_text(json.dumps(meta, indent=1))
    print(f"gaez: {len(meta['crops'])} crops, window {arrays[next(iter(arrays))].shape}")


# ---------------------------------------------------------------- Agmarknet price history
PRICE_URL = "https://api.data.gov.in/resource/35985678-0d79-46b4-9ed6-6f13308a1d24"
SAMPLE_KEY = "579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b"  # data.gov.in public test key
# order = priority: crops the wheat / paddy comparison needs most come first
COMMODITIES = ["Potato", "Paddy(Dhan)(Basmati)", "Maize", "Mustard", "Peas Wet", "Wheat", "Paddy(Dhan)(Common)", "Cotton",
               "Onion", "Garlic", "Bengal Gram(Gram)(Whole)", "Green Gram (Moong)(Whole)", "Barley (Jau)",
               "Lentil (Masur)(Whole)"]
MONTH_STEP = int(os.environ.get("PRICE_MONTH_STEP", "1"))  # 1 = every month; 2 = Jan, Mar, May … (half the calls)
FIRST_PRICE_YEAR = 2020
PAUSE = float(os.environ.get("PRICE_PAUSE", "1.2"))  # seconds between calls: the public test key is rate limited


def _page(commodity: str, state: str, offset: int = 0, limit: int = 10, date: str | None = None) -> dict:
    import httpx
    params = {"api-key": os.environ.get("DATA_GOV_IN_KEY", SAMPLE_KEY), "format": "json", "limit": limit,
              "offset": offset, "filters[Commodity]": commodity, "filters[State]": state}
    if date:
        params["filters[Arrival_Date]"] = date
    for attempt in range(8):
        try:
            time.sleep(PAUSE)
            d = httpx.get(PRICE_URL, params=params, headers={"User-Agent": "AgriSense/2.0 academic"}, timeout=25).json()
            if "rate limit" in str(d.get("error", "")).lower():
                time.sleep(20 * (attempt + 1))  # back off and retry, never record a throttled call as "no prices"
                continue
            return d
        except Exception:
            time.sleep(3 + attempt * 3)
    raise RuntimeError(f"data.gov.in kept refusing {commodity} {date or offset}")


CACHE = RAW / "mandi_month_cache.json"  # every answered month is kept, so a crash or restart never refetches it


def _month_sample(com: str, state: str, year: int, month: int) -> list | None:
    """All markets reporting on the 15th (else the 10th / 20th) of a month: a cross-market snapshot.
    Returns [] when the mandis genuinely reported nothing, None when the service would not answer."""
    for day in (15, 10, 20):
        d = dt.date(year, month, day)
        if d > dt.date.today():
            return []
        try:
            recs = _page(com, state, date=d.strftime("%d/%m/%Y")).get("records", [])
        except RuntimeError:
            return None
        if recs:
            return [(year, month, r.get("Modal_Price"), r.get("Market"), r.get("Variety")) for r in recs]
    return []


def prices(state: str = "Punjab"):
    """Monthly cross-market price snapshots from the Agmarknet archive (data.gov.in), 2019 onwards."""
    out_path = FEAT / "mandi_history.json"
    out = json.loads(out_path.read_text()) if out_path.exists() else {}
    months = [(y, m) for y in range(FIRST_PRICE_YEAR, dt.date.today().year + 1) for m in range(1, 13, MONTH_STEP)
              if dt.date(y, m, 1) <= dt.date.today()]
    for com in COMMODITIES:
        if com in out:
            continue
        t0 = time.time()
        total = int(_page(com, state, 0, 1).get("total") or 0)
        if total < 500:
            print(f"  {com}: only {total} records in {state}, skipped", flush=True)
            continue
        cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
        for attempt in range(3):  # later passes retry only the months the service refused
            todo = [ym for ym in months if f"{com}|{state}|{ym[0]}-{ym[1]:02d}" not in cache]
            if not todo:
                break
            print(f"  {com}: pass {attempt + 1}, {len(todo)} months to fetch", flush=True)
            for i, (y, m) in enumerate(todo):
                res = _month_sample(com, state, y, m)
                if res is not None:
                    cache[f"{com}|{state}|{y}-{m:02d}"] = res
                    CACHE.write_text(json.dumps(cache))
                if (i + 1) % 12 == 0:
                    print(f"    {com}: {i + 1}/{len(todo)} months", flush=True)
        missing = [ym for ym in months if f"{com}|{state}|{ym[0]}-{ym[1]:02d}" not in cache]
        chunks = [cache.get(f"{com}|{state}|{y}-{m:02d}", []) for y, m in months]
        recs = []
        for ch in chunks:
            for y, m, p, mk, var in ch:
                try:
                    p = float(p)
                except (TypeError, ValueError):
                    continue
                if p > 0:
                    recs.append((y, m, p, mk, var))
        if not recs:
            print(f"  {com}: no prices returned", flush=True)
            continue
        df = pd.DataFrame(recs, columns=["year", "month", "price", "market", "variety"])
        med = df.price.median()
        df = df[(df.price > med / 5) & (df.price < med * 5)]  # drop unit slips (Rs/kg typed as Rs/q etc.)
        monthly = df.groupby(["year", "month"]).price.median().reset_index()
        yearly = monthly.groupby("year").price.median()
        nmonths = monthly.groupby("year").size()
        out[com] = {"state": state, "archive_records": total, "sampled": int(len(df)), "markets": int(df.market.nunique()),
                    "method": f"median over Punjab mandis on the 15th of every {'' if MONTH_STEP == 1 else 'other '}month (10th/20th if none), then median of months",
                    "month_step": MONTH_STEP, "months_missing": len(missing),
                    "yearly_median": {int(y): round(float(v)) for y, v in yearly.items() if nmonths[y] >= max(2, 3 // MONTH_STEP)},
                    "months_per_year": {int(y): int(n) for y, n in nmonths.items()},
                    "monthly_median": {int(m): round(float(v)) for m, v in monthly.groupby("month").price.median().items()}}
        out_path.write_text(json.dumps(out, indent=1))
        print(f"  {com}: {len(df)} prices, {df.market.nunique()} markets, {len(monthly)} months, {time.time() - t0:.0f}s", flush=True)
    print(f"prices: {len(out)} commodities")


if __name__ == "__main__":
    steps = sys.argv[1:] or ["all"]
    if "all" in steps:
        steps = ["twins", "gaez", "prices"]
    for s in steps:
        {"twins": twins, "gaez": gaez, "prices": prices}[s]()
