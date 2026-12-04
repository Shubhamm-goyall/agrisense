"""
Field-level crop planner built on the district model (ml/train_district.py).

For a field it computes exactly the features the model was trained on — NASA POWER 30-yr
climatology and SoilGrids 1 km soil at the field's own coordinates — then adds:
  * FAO-56 crop water requirement from the field's own ET0 normals,
  * MSP-based economics with cost of production derived from official margins,
  * four transparent objective profiles (balanced / max profit / save water / low investment),
  * PAU-sourced intercropping options for the top crops,
  * the ECMWF 6-month seasonal forecast, applied to the months each crop will actually be in the field,
  * PAU-cited water-saving methods with the water and pumping energy they would save on this field.
"""
from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import joblib
import numpy as np
import pandas as pd

from .cache import cached

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ml"))
import train_district as TD  # noqa: E402  (shared feature definitions = no train/serve skew)
import train_forecast as TF  # noqa: E402  (weather -> yield-anomaly features, same code as training)

BUNDLE = joblib.load(ROOT / "ml" / "artifacts" / "district_model.joblib")
_FC_PATH = ROOT / "ml" / "artifacts" / "forecast_model.joblib"
FC = joblib.load(_FC_PATH) if _FC_PATH.exists() else None
FC_METRICS = json.loads((ROOT / "ml" / "artifacts" / "forecast_metrics.json").read_text()) \
    if (ROOT / "ml" / "artifacts" / "forecast_metrics.json").exists() else None
METRICS = json.loads((ROOT / "ml" / "artifacts" / "district_metrics.json").read_text())
KNOW = json.loads((ROOT / "knowledge" / "crops.json").read_text())
CROPS = KNOW["crops"]
INTERCROPS = json.loads((ROOT / "knowledge" / "intercropping.json").read_text())
DAYS = TD.DAYS
WS = json.loads((ROOT / "knowledge" / "water_saving.json").read_text())
KWH_PER_M3 = 30 / (367 * 0.45)  # 30 m head, 45 % pump-set efficiency (see SOURCES["PUMP"])
MOTOR_KW = 7.46                  # 10 HP motor

SEASON_CROPS = {
    "Kharif": ["rice", "maize", "cotton", "bajra", "moong", "urad", "arhar", "groundnut", "sesamum", "jowar", "soybean", "guar"],
    "Rabi": ["wheat", "mustard", "gram", "barley", "masoor", "peas", "sugarcane"],
    "Zaid": ["sunflower", "sugarcane", "moong", "maize", "groundnut"],
}
# irrigation choice -> share of cropped area irrigated (the model's irrigation feature)
IRRIGATION_RATIO = {"rainfed": 0.1, "partial": 0.55, "assured": 0.97}

# The seasonal forecast enters the ranking through what it actually changes: the calibrated yield
# (-> profit) and the FAO-56 water budget. A separate "forecast" weight was tried and removed: after
# calibration it was ~constant across Punjab crops, so it only looked like it mattered.
OBJECTIVES = {
    "balanced":   {"suit": 0.40, "profit": 0.30, "water": 0.30, "cost": 0.00},
    "profit":     {"suit": 0.30, "profit": 0.70, "water": 0.00, "cost": 0.00},
    "water":      {"suit": 0.30, "profit": 0.20, "water": 0.50, "cost": 0.00},
    "low_cost":   {"suit": 0.30, "profit": 0.20, "water": 0.00, "cost": 0.50},
}


# ------------------------------------------------------------------ inputs at the field
@cached(ttl=86400 * 90, persist="power_climatology")
def power_climatology(lat: float, lon: float) -> dict:
    r = httpx.get("https://power.larc.nasa.gov/api/temporal/climatology/point", params={
        "parameters": "T2M,T2M_MAX,T2M_MIN,PRECTOTCORR,RH2M,ALLSKY_SFC_SW_DWN", "community": "AG",
        "longitude": round(lon, 4), "latitude": round(lat, 4), "format": "JSON"}, timeout=40)
    r.raise_for_status()
    return r.json()["properties"]["parameter"]


SOIL_DIV = {"phh2o": 10, "soc": 10, "nitrogen": 100, "clay": 10, "sand": 10, "silt": 10, "cec": 10, "bdod": 100}
SOIL_DEPTHS = ("0-5cm", "5-15cm", "15-30cm")
_SOIL_LOCAL: dict = {}


def _soil_local(lat: float, lon: float) -> dict | None:
    """SoilGrids from the Punjab clip on disk (ml/fetch_data.py soil_punjab): the same pixels the live read
    returns, in under a millisecond and without the network. None if the clip is missing or the point is off it."""
    if "arrs" not in _SOIL_LOCAL:
        base = ROOT / "data" / "features" / "soilgrids_punjab_1km"
        try:
            from affine import Affine
            from pyproj import Transformer
            meta = json.loads(base.with_suffix(".json").read_text())
            with np.load(base.with_suffix(".npz")) as z:
                _SOIL_LOCAL["arrs"] = {k: z[k] for k in z.files}
            _SOIL_LOCAL["inv"] = ~Affine(*meta["transform"])
            _SOIL_LOCAL["to"] = Transformer.from_crs("EPSG:4326", meta["crs"], always_xy=True)
            _SOIL_LOCAL["nodata"] = meta["nodata"]
        except Exception:
            _SOIL_LOCAL["arrs"] = None
    arrs = _SOIL_LOCAL["arrs"]
    if not arrs:
        return None
    x, y = _SOIL_LOCAL["to"].transform(lon, lat)
    col, row = _SOIL_LOCAL["inv"] * (x, y)
    row, col = int(np.floor(row)), int(np.floor(col))
    h, w = next(iter(arrs.values())).shape
    if not (0 <= row < h and 0 <= col < w):
        return None

    def at(r, c):
        out = {}
        for prop, d in SOIL_DIV.items():
            vals = [float(arrs[f"{prop}|{dep}"][r, c]) for dep in SOIL_DEPTHS]
            vals = [v / d for v in vals if v != _SOIL_LOCAL["nodata"] and v > 0]
            if vals:
                out[prop] = sum(vals) / len(vals)
        return out

    out = at(row, col)
    if len(out) < len(SOIL_DIV):  # SoilGrids masks built-up 1 km cells: a farm at a town's edge takes the nearest
        ring = sorted(((dr, dc) for dr in range(-2, 3) for dc in range(-2, 3) if dr or dc),  # fully mapped cell <= 2 km
                      key=lambda t: t[0] ** 2 + t[1] ** 2)
        for dr, dc in ring:
            if 0 <= row + dr < h and 0 <= col + dc < w and len(near := at(row + dr, col + dc)) == len(SOIL_DIV):
                return near
    return out


def soil_1km(lat: float, lon: float) -> dict:
    """Same rasters and depth-averaging the model was trained on (SoilGrids 2.0, 1 km, 0-30 cm). Read from the
    local Punjab clip when present, else live from ISRIC."""
    local = _soil_local(lat, lon)
    return local if local is not None else _soil_1km_live(lat, lon)


@cached(ttl=86400 * 365, persist="soil_1km")
def _soil_1km_live(lat: float, lon: float) -> dict:
    os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
    import rasterio
    from pyproj import Transformer

    def read(args):
        prop, depth, d = args
        url = (f"/vsicurl/https://files.isric.org/soilgrids/latest/data_aggregated/1000m/{prop}/"
               f"{prop}_{depth}_mean_1000.tif")
        try:
            with rasterio.open(url) as src:
                x, y = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True).transform(lon, lat)
                v = float(next(src.sample([(x, y)]))[0])
                return prop, (v / d if v != src.nodata and v > 0 else None)
        except Exception:
            return prop, None

    jobs = [(p, dep, d) for p, d in {"phh2o": 10, "soc": 10, "nitrogen": 100, "clay": 10, "sand": 10,
                                      "silt": 10, "cec": 10, "bdod": 100}.items() for dep in ("0-5cm", "5-15cm", "15-30cm")]
    vals: dict[str, list] = {}
    with ThreadPoolExecutor(max_workers=12) as pool:
        for prop, v in pool.map(read, jobs):
            if v is not None:
                vals.setdefault(prop, []).append(v)
    return {p: sum(v) / len(v) for p, v in vals.items()}


# ------------------------------------------------------------------ explanations (SHAP)
FEATURE_TEXT = {
    "win_temp": ("Avg. temperature while in the field", "°C"), "win_tmax": ("Hottest day while in the field", "°C"),
    "win_tmin": ("Coldest night while in the field", "°C"), "win_rain": ("Rain while in the field", "mm"),
    "win_rh": ("Humidity while in the field", "%"), "win_solar": ("Sunlight while in the field", "kWh/m²/day"),
    "win_months": ("Months in the field", ""), "ann_temp": ("Annual mean temperature", "°C"),
    "ann_rain": ("Annual rainfall", "mm"), "monsoon_share": ("Share of rain in monsoon", ""),
    "coldest": ("Coldest month", "°C"), "hottest": ("Hottest month", "°C"), "phh2o": ("Soil pH", ""),
    "soc": ("Soil organic carbon", "g/kg"), "nitrogen": ("Soil total nitrogen", "g/kg"), "clay": ("Clay", "%"),
    "sand": ("Sand", "%"), "silt": ("Silt", "%"), "cec": ("Cation exchange capacity", "cmol/kg"),
    "bdod": ("Soil bulk density", "g/cm³"), "irrigation": ("Irrigation", "share"), "crop_code": ("Crop itself", ""),
}
_WHY_MEMO: dict[tuple, np.ndarray] = {}  # feature row -> SHAP values (permutation SHAP is the slow part of a plan)


def explain(df: pd.DataFrame) -> list[list[dict]]:
    """Top permutation-SHAP contributions (log-odds) of the land-suitability model, per crop row.
    Additive by construction (see ml/explain.py); crop identity is left out of the display."""
    keys = [tuple(None if pd.isna(v) else round(float(v), 6) for v in df.iloc[i][TD.FEATURES]) for i in range(len(df))]
    todo = [i for i, k in enumerate(keys) if k not in _WHY_MEMO]
    if todo:  # the same field re-planned for another goal or water source has the same rows: explain those once
        try:
            from explain import shap_values
            sv, _ = shap_values(BUNDLE["clf_agro"], BUNDLE["background"], TD.FEATURES, df.iloc[todo], max_evals=120)
        except Exception:
            return [[] for _ in range(len(df))]
        for j, i in enumerate(todo):
            if len(_WHY_MEMO) > 4000:
                _WHY_MEMO.pop(next(iter(_WHY_MEMO)))
            _WHY_MEMO[keys[i]] = sv[j]
    sv = np.array([_WHY_MEMO[k] for k in keys])
    out = []
    for i in range(len(df)):
        contrib = [(f, float(sv[i, j])) for j, f in enumerate(TD.FEATURES) if f != "crop_code"]
        contrib.sort(key=lambda t: -abs(t[1]))
        rows = []
        for f, v in contrib[:5]:
            label, unit = FEATURE_TEXT.get(f, (f, ""))
            val = df.iloc[i][f]
            rows.append({"feature": f, "label": label, "unit": unit, "impact": round(v, 3),
                         "value": None if pd.isna(val) else round(float(val), 2)})
        out.append(rows)
    return out


def warm() -> None:
    """Load SHAP and run the models once, so the first farmer after a restart does not wait ~2 s extra."""
    try:
        explain(BUNDLE["background"].head(1))
    except Exception:
        pass


# ------------------------------------------------------------------ model scoring
def _climate(clim: dict, crop: str, adj: dict | None) -> dict:
    """Model climate features; with a forecast, the in-field (win_*) features come from the adjusted climate
    while the annual context features stay on the long-term normal."""
    f = TD.climate_features(clim, crop)
    if adj is not None:
        f.update({k: v for k, v in TD.climate_features(adj, crop).items() if k.startswith("win_")})
    return f


def _rows(clim: dict, soil: dict, irrigation: str, state: str | None, clim_by_crop: dict | None = None) -> pd.DataFrame:
    rows = []
    for i, crop in enumerate(BUNDLE["crop_ids"]):
        rows.append({**_climate(clim, crop, (clim_by_crop or {}).get(crop)), **{k: soil.get(k, np.nan) for k in TD.SOIL_KEYS},
                     "irrigation": IRRIGATION_RATIO[irrigation], "crop_code": i, "crop": crop,
                     "state_prior": BUNDLE["state_prior"].get(f"{state}|{crop}", BUNDLE["national_prior"].get(crop, 0)),
                     "state_yield": BUNDLE["state_yield"].get(f"{state}|{crop}")})
    df = pd.DataFrame(rows)
    if "state_prior" in BUNDLE["features_reg"]:
        df["state_prior_y"] = [BUNDLE["state_yield"].get(f"{state}|{c}", BUNDLE["national_yield"].get(c)) for c in df.crop]
    return df


def score(clim: dict, soil: dict, irrigation: str, state: str | None, clim_by_crop: dict | None = None,
          with_why: bool = True, why_for: list[str] | None = None) -> pd.DataFrame:
    """Model scores for every crop. SHAP reasons (the slow part) only for `why_for` crops when given: a plan shows
    reasons for the season's candidates, not for all 20 crops."""
    df = _rows(clim, soil, irrigation, state, clim_by_crop)
    df["p_land"] = BUNDLE["clf_agro"].predict_proba(df[TD.FEATURES])[:, 1]
    df["p_local"] = BUNDLE["clf"].predict_proba(df[BUNDLE["features_clf"]])[:, 1]
    Xr = df.copy()
    if "state_prior" in BUNDLE["features_reg"]:
        Xr["state_prior"] = Xr["state_prior_y"]
    df["yield_t_ha"] = np.exp(BUNDLE["reg"].predict(Xr[BUNDLE["features_reg"]]))
    bands = BUNDLE["bands"]
    df["yield_lo"] = [y * bands.get(c, {}).get("lo", 0.75) for y, c in zip(df.yield_t_ha, df.crop)]
    df["yield_hi"] = [y * bands.get(c, {}).get("hi", 1.25) for y, c in zip(df.yield_t_ha, df.crop)]
    df["why"] = [[] for _ in range(len(df))]
    if with_why:
        rows = df.index[df.crop.isin(why_for)] if why_for is not None else df.index
        if len(rows):
            df.loc[rows, "why"] = pd.Series(explain(df.loc[rows].reset_index(drop=True)), index=rows)
    return df


# ------------------------------------------------------------------ seasonal forecast (delta method)
def window_months(crop: str, season: str | None = None, today=None) -> list[tuple[int, int]]:
    """(year, month 1-12) of every month the crop's model window covers, for the season this plan refers to."""
    start = season_start(crop, today, season)
    out, year, prev = [], start.year, None
    for i in TD.WINDOWS[crop]:
        if prev is not None and i < prev:
            year += 1
        out.append((year, i + 1))
        prev = i
    return out


def outlook_climate(clim: dict, outlook: dict | None, crop: str, season: str | None = None, today=None) -> tuple[dict | None, list[dict]]:
    """Add the seasonal forecast's monthly anomalies to the 30-yr POWER normals, but only for the calendar months
    this crop will be in the field and the forecast reaches. Returns (adjusted climate or None, covered months)."""
    if not outlook or not outlook.get("months"):
        return None, []
    fc = {(m["year"], m["month"]): m for m in outlook["months"]}
    hits = [fc[ym] for ym in window_months(crop, season, today) if ym in fc]
    if not hits:
        return None, []
    adj = {k: dict(v) for k, v in clim.items()}
    for m in hits:
        key = TD.MONTHS[m["month"] - 1]
        for k in ("T2M", "T2M_MAX", "T2M_MIN"):
            adj[k][key] += m["temp_anom"]
        adj["PRECTOTCORR"][key] = max(0.0, adj["PRECTOTCORR"][key] + m["rain_anom"] / DAYS[m["month"] - 1])
        adj["ALLSKY_SFC_SW_DWN"][key] = max(0.5, adj["ALLSKY_SFC_SW_DWN"][key] + m["solar_anom"])
    return adj, hits


_Q_PATH = ROOT / "data" / "features" / "district_daily_quantiles.json"
_DAILY_Q = json.loads(_Q_PATH.read_text()) if _Q_PATH.exists() else {}
_LOCS = json.loads((ROOT / "data" / "features" / "district_locations.json").read_text())


def daily_quantiles(lat: float, lon: float) -> dict | None:
    """Daily Tmax/Tmin distribution per calendar month at the nearest district centre (NASA POWER 1997-2023)."""
    best, bd = None, 1e9
    for k, q in _DAILY_Q.items():
        loc = _LOCS.get(k)
        if loc:
            d = (loc["lat"] - lat) ** 2 + ((loc["lon"] - lon) * np.cos(np.radians(lat))) ** 2
            if d < bd:
                best, bd = q, d
    return best


def forecast_effect(crop: str, clim: dict, hits: list[dict], irrigation_share: float, season: str | None = None,
                    today=None, quant: dict | None = None, punjab: bool = False) -> dict | None:
    """Expected yield change for this crop from the seasonal forecast, using the weather -> yield model.
    Months the forecast does not reach are taken as normal. Returns the change relative to a normal year."""
    if FC is None or not hits:
        return None
    months = window_months(crop, season, today)
    dT = {(m["year"], m["month"]): m["temp_anom"] for m in hits}
    dP = {(m["year"], m["month"]): m["rain_anom"] for m in hits}
    dS = {(m["year"], m["month"]): m.get("solar_anom", 0.0) for m in hits}
    nT = {i + 1: clim["T2M"][TD.MONTHS[i]] for i in range(12)}
    nP = {i + 1: clim["PRECTOTCORR"][TD.MONTHS[i]] * DAYS[i] for i in range(12)}
    # expected extra hot days / frost nights from each forecast month's temperature anomaly (delta method)
    dX = {(m["year"], m["month"]): TF.expected_extremes(quant, m["month"], m["temp_anom"], m["days"])
          for m in hits} if quant else {}
    f = TF.anomaly_features(months, dT, dP, dS, nT, nP, dX)
    f0 = TF.anomaly_features(months, {}, {}, {}, nT, nP, {})
    code = FC["crop_ids"].index(crop)
    X = pd.DataFrame([{**f, "irrigation": irrigation_share, "crop_code": code},
                      {**f0, "irrigation": irrigation_share, "crop_code": code}])[FC["features"]]
    a, b = FC["model"].predict(X)
    # scale by how much of the model's swing showed up in years it never saw (per crop, 0..1)
    calib = FC.get("calibration", {})
    cal = calib.get(crop, calib.get("_all", 1.0))
    if punjab and crop in calib.get("punjab", {}):
        cal = calib["punjab"][crop]  # what held up in Punjab's own districts
    raw = float(a - b)
    effect = raw * cal
    return {"pct": float(np.exp(effect) - 1), "raw_pct": float(np.exp(raw) - 1), "calibration": cal,
            "dT_win": round(f["dT_win"], 2), "dT_late": round(f["dT_late"], 2), "dP_win": round(f["dP_win"], 3),
            "hot35_win": round(f["hot35_win"], 1), "hot35_late": round(f["hot35_late"], 1), "frost_win": round(f["frost_win"], 1),
            "sd_pct": round(float(np.exp(FC["resid_sd"]) - 1) * 100, 1)}


def outlook_water(et0_month: list[float], rain_month: list[float], temp_month: list[float | None], hits: list[dict]):
    """Forecast-adjusted monthly ET0 and rain for the water balance: rain + anomaly; ET0 scaled with the
    Hargreaves temperature term (T + 17.8)."""
    et0, rain = list(et0_month), list(rain_month)
    for m in hits:
        i = m["month"] - 1
        rain[i] = max(0.0, rain[i] + m["rain_anom"])
        t = temp_month[i] if temp_month else None
        if t is not None:
            et0[i] *= (t + m["temp_anom"] + 17.8) / (t + 17.8)
    return et0, rain


def outlook_signals(crop: str, clim: dict, hits: list[dict]) -> list[str]:
    """Plain signals from the forecast for the months this crop is in the field (keys translated in the UI)."""
    if not hits:
        return []
    sig = []
    normal_rain = sum(clim["PRECTOTCORR"][TD.MONTHS[m["month"] - 1]] * m["days"] for m in hits)
    rain_anom = sum(m["rain_anom"] for m in hits)
    t_anom = float(np.mean([m["temp_anom"] for m in hits]))
    if normal_rain > 5 and rain_anom / normal_rain >= 0.25:
        sig.append("wetter")
    elif normal_rain > 5 and rain_anom / normal_rain <= -0.25:
        sig.append("drier")
    if t_anom >= 0.75:
        sig.append("warmer")
    elif t_anom <= -0.75:
        sig.append("cooler")
    # wheat/barley grain filling falls in March-April in Punjab; heat then is the main yield risk
    if crop in ("wheat", "barley") and any(m["month"] in (3, 4) and m["temp_anom"] >= 1.0 for m in hits):
        sig.append("heat_grainfill")
    return sig


# ------------------------------------------------------------------ water-saving methods
def water_saving(crop: str, irrigation_mm: float, sand: float | None) -> list[dict]:
    """PAU-cited methods for this crop with the water (m³/acre) and pumping energy they would save.
    Savings of different methods overlap, so they are shown one by one and never added up."""
    out = []
    for t in WS["methods"]:
        spec = t["crops"].get(crop) or (t["crops"].get("*") if irrigation_mm > 0 else None)
        if not spec:
            continue
        light = t["soil"] == "not_light" and sand is not None and sand > WS["light_soil_sand"]
        pct = spec["pct"]
        m3 = [irrigation_mm * p * 4.047 for p in pct] if pct and irrigation_mm > 0 else None  # 1 mm on 1 acre = 4.047 m³
        out.append({"id": t["id"], "name": t["name"], "how": t["how"], "cost": t["cost"], "ref": spec["ref"],
                    "general_ref": t.get("ref"), "pct": pct, "suitable": not light,
                    "m3_acre": [round(v) for v in m3] if m3 else None,
                    "kwh_acre": [round(v * KWH_PER_M3) for v in m3] if m3 else None,
                    "motor_hours_acre": [round(v * KWH_PER_M3 / MOTOR_KW, 1) for v in m3] if m3 else None})
    cost_rank = {"low": 0, "medium": 1, "high": 2}
    out.sort(key=lambda r: (not r["suitable"], cost_rank[r["cost"]], -(sum(r["pct"]) / 2 if r["pct"] else 0)))
    return out


# ------------------------------------------------------------------ FAO-56 water
def kc_curve(crop: str, days: int | None = None, spec: dict | None = None) -> list[float]:
    spec = spec or CROPS[crop]
    kc_ini, kc_mid, kc_end = spec["kc"]
    a, b, c, d = spec["stages"]
    if days:  # e.g. 65-day summer moong: scale the FAO-56 stages
        f = days / (a + b + c + d)
        a, b, c, d = (max(1, round(x * f)) for x in (a, b, c, d))
    return ([kc_ini] * a + [kc_ini + (kc_mid - kc_ini) * i / b for i in range(b)] + [kc_mid] * c
            + [kc_mid + (kc_end - kc_mid) * i / d for i in range(d)])


def effective_rain(p_month: float) -> float:
    """USDA-SCS monthly effective rainfall (FAO CROPWAT default)."""
    return p_month * (125 - 0.2 * p_month) / 125 if p_month < 250 else 125 + 0.1 * p_month


def water_need(crop: str, et0_month: list[float], rain_month: list[float], start=None, days: int | None = None,
               spec: dict | None = None) -> dict:
    spec = spec or CROPS[crop]
    kc = kc_curve(crop, days, spec)
    m0 = start.month - 1 if start else spec["sow_month"] - 1
    etc, peff = 0.0, 0.0
    month, dom = m0, (start.day - 1 if start else 9)  # default: sow around the 10th
    deficit, irr_days = 0.0, []
    fixed = set(spec.get("irrigation_fixed", []))
    for day, k in enumerate(kc):
        m = month % 12
        e = k * et0_month[m] / DAYS[m]
        r = effective_rain(rain_month[m]) / DAYS[m]  # prorated: only the days the crop is in the field
        etc += e
        peff += r
        deficit = max(0.0, deficit + e - r)
        if day in fixed or (deficit >= 75 and day < len(kc) - 15):  # PAU stage irrigation, or ~75 mm deficit
            irr_days.append(day)
            deficit = 0.0
        dom += 1
        if dom >= DAYS[m]:
            dom, month = 0, month + 1
    extra = spec.get("extra_water", 0)
    net = max(0.0, etc - peff) + extra
    return {"etc_mm": round(etc), "eff_rain_mm": round(peff), "irrigation_mm": round(net),
            "irrigations": len(irr_days) if not spec.get("extra_water") else int(round(net / 75)), "m3_per_acre": round(net * 10 / 2.471), "days": len(kc),
            "irrigation_days": irr_days}


MISSED_AFTER_DAYS = 240  # next window this far away = this season's window has passed


def _windows(crop: str, season: str | None, spec: dict | None = None) -> list[dict]:
    c = spec or CROPS[crop]
    ws = c.get("windows") or [{"id": "main", "start": f"{c['sow_month']:02d}-01",
                               "end": f"{c['sow_month']:02d}-28", "ref": c.get("sow_ref")}]
    own = [w for w in ws if w.get("season") == season]
    return own or [w for w in ws if not w.get("season")] or ws


def _occurrence(w: dict, year: int) -> dict:
    import datetime as dt
    start = dt.date(year, int(w["start"][:2]), int(w["start"][3:]))
    out = {"start": start}
    for k in ("opt_start", "opt_end", "end", "late_end", "very_late_end"):
        if w.get(k):
            d = dt.date(year, int(w[k][:2]), int(w[k][3:]))
            out[k] = d if d >= start else dt.date(year + 1, d.month, d.day)
    return out


def sow_plan(crop: str, today=None, season: str | None = None, spec: dict | None = None) -> dict:
    """When this crop can be sown, seen from `today`, using PAU sowing windows:
    open (inside the window) · late / very_late (PAU's late-sowing window, with its varieties and yield loss)
    · upcoming (window ahead) · missed (this season's window has passed; date = next year's window)."""
    import datetime as dt
    today = today or dt.date.today()
    best = None
    for i, w in enumerate(_windows(crop, season, spec)):
        for year in (today.year - 1, today.year, today.year + 1):
            o = _occurrence(w, year)
            last = o.get("very_late_end") or o.get("late_end") or o["end"]
            if last < today:
                continue
            if today < o["start"]:
                status, date, deadline = "upcoming", o.get("opt_start", o["start"]), o["end"]
            elif today <= o["end"]:
                status, date, deadline = "open", today, o["end"]
            elif o.get("late_end") and today <= o["late_end"]:
                status, date, deadline = "late", today, o["late_end"]
            else:
                status, date, deadline = "very_late", today, last
            if status == "upcoming" and (date - today).days > MISSED_AFTER_DAYS:
                status = "missed"
            opt_end = o.get("opt_end") or o["end"]
            weeks = max(0.0, (date - opt_end).days / 7) if w.get("penalty_q_week") else 0.0
            var = (w.get("varieties") or {}).get({"late": "late", "very_late": "very_late"}.get(status, "main"))
            cand = {"date": date, "status": status, "deadline": deadline, "window_id": w["id"],
                    "start": o["start"], "end": o["end"], "late_end": o.get("late_end"),
                    "days_left": (deadline - today).days if status in ("open", "late", "very_late") else None,
                    "days_to_start": (date - today).days, "penalty_q_acre": round(weeks * w.get("penalty_q_week", 0), 1),
                    "penalty_rule": (f"{w['penalty_q_week']} q/acre less per week after {opt_end:%d %b}"
                                     if w.get("penalty_q_week") else None),
                    "varieties": var, "note": w.get("note"), "days": w.get("days"), "ref": w.get("ref")}
            # first window that is sowable now wins; otherwise the earliest one ahead (main window on ties)
            if best is None or (cand["status"] in ("open", "late", "very_late") and best["status"] not in ("open", "late", "very_late")) \
                    or (best["status"] in ("upcoming", "missed") and cand["status"] in ("upcoming", "missed") and cand["date"] < best["date"] and i == 0):
                best = cand
            break
    return best


def sow_json(sp: dict) -> dict:
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in sp.items()}


def season_start(crop: str, today=None, season: str | None = None):
    """The sowing date this plan refers to (see sow_plan)."""
    return sow_plan(crop, today, season)["date"]


def calendar(crop: str, water: dict, start=None) -> dict:
    """Dated season plan: sowing, PAU fertiliser steps, FAO-56 irrigation events, harvest."""
    import datetime as dt
    start = start or season_start(crop)
    ev = [{"day": 0, "type": "sow", "date": start.isoformat()}]
    fert = CROPS[crop].get("fertilizer")
    if fert:
        for st in fert["steps"]:
            ev.append({"day": st["day"], "type": "fertilizer", "date": (start + dt.timedelta(days=st["day"])).isoformat(),
                       "items": st["items"], "when": st["when"], "alt": st.get("alt"), "cond": st.get("cond")})
    for i, d in enumerate(water.get("irrigation_days", []) if crop != "rice" else []):
        ev.append({"day": d, "type": "irrigation", "n": i + 1, "date": (start + dt.timedelta(days=d)).isoformat()})
    ev.append({"day": water["days"], "type": "harvest", "date": (start + dt.timedelta(days=water["days"])).isoformat()})
    ev.sort(key=lambda e: (e["day"], {"sow": 0, "fertilizer": 1, "irrigation": 2, "harvest": 3}[e["type"]]))
    return {"start": start.isoformat(), "events": ev, "fert_ref": fert["ref"] if fert else None,
            "fert_total": fert["total"] if fert else None,
            "note": "Rice irrigation in Punjab is kept as standing water; the schedule shows the crop's water need only."
                    if crop == "rice" else None}


# ------------------------------------------------------------------ economics
def economics(crop: str, y: float, lo: float, hi: float) -> dict | None:
    c = CROPS[crop]
    if not c.get("msp"):
        return None
    q = y * 10
    nat_q = BUNDLE["national_yield"].get(crop, y) * 10
    cost_ha = c["cost_per_q"] * nat_q
    gross = c["msp"] * q
    per_acre = 1 / 2.471
    return {"msp": c["msp"], "msp_ref": c["msp_ref"], "cost_per_q": c["cost_per_q"],
            "cost_acre": round(cost_ha * per_acre), "gross_acre": round(gross * per_acre),
            "profit_acre": round((gross - cost_ha) * per_acre),
            "profit_lo_acre": round((c["msp"] * lo * 10 - cost_ha) * per_acre),
            "profit_hi_acre": round((c["msp"] * hi * 10 - cost_ha) * per_acre),
            "breakeven_q_acre": round(cost_ha / c["msp"] * per_acre, 1)}


def _minmax(xs: list[float | None], invert=False) -> list[float]:
    vals = [x for x in xs if x is not None]
    if not vals:
        return [0.5] * len(xs)
    lo, hi = min(vals), max(vals)
    out = []
    for x in xs:
        if x is None:
            out.append(0.0)
            continue
        v = 0.5 if hi == lo else (x - lo) / (hi - lo)
        out.append(1 - v if invert else v)
    return out


def plan(lat: float, lon: float, state: str | None, season: str, irrigation: str, objective: str,
         et0_month: list[float], rain_month: list[float], outlook: dict | None = None,
         temp_month: list[float | None] | None = None, with_why: bool = True, today=None) -> dict:
    clim = power_climatology(lat, lon)
    soil = soil_1km(lat, lon)
    cands = SEASON_CROPS[season]
    adj, hits = {}, {}
    for crop in BUNDLE["crop_ids"]:
        adj[crop], hits[crop] = outlook_climate(clim, outlook, crop, season if crop in cands else None, today)
    use_fc = any(hits[c] for c in cands)
    quant = daily_quantiles(lat, lon) if use_fc else None
    df = score(clim, soil, irrigation, state, clim_by_crop=adj if use_fc else None, with_why=with_why,
               why_for=cands).set_index("crop")
    normal = score(clim, soil, irrigation, state, with_why=False).set_index("crop") if use_fc else df
    items = []
    for crop in cands:
        r, r0 = df.loc[crop], normal.loc[crop]
        sp = sow_plan(crop, today, season)
        et0_c, rain_c = outlook_water(et0_month, rain_month, temp_month, hits[crop])
        w = water_need(crop, et0_c, rain_c, sp["date"], sp.get("days"))
        w0 = water_need(crop, et0_month, rain_month, sp["date"], sp.get("days")) if hits[crop] else w
        win = window_months(crop, season, today)
        # normal-year yield from the district model, moved by the forecast (weather -> yield model),
        # then PAU's late-sowing loss (only where PAU publishes one, i.e. wheat)
        fe = forecast_effect(crop, clim, hits[crop], IRRIGATION_RATIO[irrigation], season, today, quant,
                             punjab=(state or "").lower() == "punjab")
        mult = 1 + fe["pct"] if fe else 1.0
        pen = sp["penalty_q_acre"] * 2.471 / 10  # q/acre -> t/ha
        y_t, y_lo, y_hi = (max(0.0, float(v) * mult - pen) for v in (r0.yield_t_ha, r0.yield_lo, r0.yield_hi))
        y_norm = max(0.0, float(r0.yield_t_ha) - pen)
        econ = economics(crop, y_t, y_lo, y_hi)
        k = CROPS[crop]
        months_in_field = w["days"] / 30.4
        items.append({
            "months": round(months_in_field, 1),
            "id": crop, "name": k["en"], "hi": k["hi"], "pa": k["pa"], "emoji": k["emoji"], "color": k["color"],
            "season": k["season"], "sow": k["sow"], "sow_ref": k.get("sow_ref"),
            "p_land": float(r.p_land), "p_local": float(r.p_local), "state_share": None,
            "yield_t_ha": y_t, "yield_lo": y_lo, "yield_hi": y_hi,
            "yield_q_acre": round(y_t * 10 / 2.471, 1),
            "yield_lo_q_acre": round(y_lo * 10 / 2.471, 1),
            "yield_hi_q_acre": round(y_hi * 10 / 2.471, 1),
            "yield_model_q_acre": round(float(r0.yield_t_ha) * 10 / 2.471, 1),
            "sowing": sow_json(sp),
            "forecast": {"covered": [f"{m['year']}-{m['month']:02d}" for m in hits[crop]], "window": len(win),
                         "from": f"{win[0][0]}-{win[0][1]:02d}", "to": f"{win[-1][0]}-{win[-1][1]:02d}",
                         "temp_anom": round(float(np.mean([m["temp_anom"] for m in hits[crop]])), 2) if hits[crop] else None,
                         "rain_anom_mm": round(sum(m["rain_anom"] for m in hits[crop])) if hits[crop] else None,
                         "p_land_normal": float(r0.p_land), "p_local_normal": float(r0.p_local),
                         "yield_q_acre_normal": round(y_norm * 10 / 2.471, 1),
                         "yield_change_pct": round(fe["pct"] * 100, 1) if fe else 0.0,
                         "effect": fe,
                         "irrigation_mm_normal": w0["irrigation_mm"],
                         "signals": outlook_signals(crop, clim, hits[crop])},
            "water_saving": water_saving(crop, w["irrigation_mm"], soil.get("sand")),
            "water": w, "econ": econ, "why": r.why, "calendar": calendar(crop, w, sp["date"]),
            "intercrops": [ic for ic in INTERCROPS if ic["main"] == crop],
        })
    wts = OBJECTIVES[objective]
    suit = [0.6 * i["p_land"] + 0.4 * i["p_local"] for i in items]
    # compare profit per month of land use, so an 11-month cane crop is not compared with a 4-month crop as equals
    prof = _minmax([i["econ"]["profit_acre"] / i["months"] if i["econ"] else None for i in items])
    wat = _minmax([i["water"]["irrigation_mm"] for i in items], invert=True)
    cost = _minmax([i["econ"]["cost_acre"] if i["econ"] else None for i in items], invert=True)
    for i, s, p, wv, c in zip(items, suit, prof, wat, cost):
        parts = {"suit": s, "profit": p, "water": wv, "cost": c}
        i["components"] = parts
        i["score"] = sum(wts[k] * parts[k] for k in wts)
        i["suitability"] = s
    # crops whose sowing window for this season has already passed go to the end (shown as "next year")
    items.sort(key=lambda i: (i["sowing"]["status"] == "missed", -i["score"]))
    fc_months = outlook["months"] if outlook else []
    return {"ranked": items, "objective": objective, "weights": wts, "season": season, "irrigation": irrigation,
            "outlook": {"model": outlook.get("model") if outlook else None, "months": fc_months, "applied": use_fc,
                        "normals": {f"{m['year']}-{m['month']:02d}": {"temp": clim["T2M"][TD.MONTHS[m["month"] - 1]],
                                    "rain": round(clim["PRECTOTCORR"][TD.MONTHS[m["month"] - 1]] * m["days"], 1)}
                                    for m in fc_months}},
            "inputs": {"climate": {k: clim[k] for k in ("T2M", "PRECTOTCORR", "RH2M")}, "soil": soil},
            "model": {"name": "Gradient boosting (district model)", "selected": METRICS["selected"],
                      "districts": METRICS["data"]["districts"]}}


# ------------------------------------------------------------------ the next 12 months on this field
CYCLE = ["Rabi", "Zaid", "Kharif"]


def year_plan(lat, lon, state, first_season: str, irrigation: str, objective: str, et0_month, rain_month,
              outlook=None, temp_month=None, today=None) -> dict:
    """A dated rotation from today: for each season in turn, the best-ranked crop whose PAU sowing window
    can still be met once the field is free again (harvest + 7 days). Main seasons (Rabi, Kharif) need some
    model support (suitability >= 0.05); the spring/summer slot takes PAU's short catch crops (e.g. summer
    moong after wheat). Sugarcane is left out: it occupies the field for a whole year."""
    import datetime as dt
    today = today or dt.date.today()
    free, slots = today, []
    i0 = CYCLE.index(first_season)
    for k in range(3):
        season = CYCLE[(i0 + k) % 3]
        rec = plan(lat, lon, state, season, irrigation, objective, et0_month, rain_month, outlook, temp_month,
                   with_why=False, today=free)
        # a spring/summer catch crop must be off the field before the next main crop's sowing deadline
        must_end = None
        if season == "Zaid":
            nxt = plan(lat, lon, state, "Kharif", irrigation, objective, et0_month, rain_month, outlook, temp_month,
                       with_why=False, today=free)["ranked"]
            main = next((a for a in nxt if a["suitability"] >= 0.05 and a["sowing"]["status"] != "missed"), None)
            if main:
                must_end = dt.date.fromisoformat(main["sowing"]["deadline"])
        pick = None
        for it in rec["ranked"]:
            sp = it["sowing"]
            sow = dt.date.fromisoformat(sp["date"])
            if it["id"] == "sugarcane" or sp["status"] == "missed" or (sow - today).days > 330:
                continue
            if season != "Zaid" and it["suitability"] < 0.05:
                continue
            harvest = sow + dt.timedelta(days=it["water"]["days"])
            if must_end and harvest + dt.timedelta(days=7) > must_end:
                continue
            pick = {"season": season, "crop": {k2: it[k2] for k2 in ("id", "name", "pa", "hi", "emoji", "color")},
                    "sowing": sp, "harvest": harvest.isoformat(), "days": it["water"]["days"],
                    "yield_q_acre": it["yield_q_acre"], "yield_lo_q_acre": it["yield_lo_q_acre"],
                    "yield_hi_q_acre": it["yield_hi_q_acre"], "profit_acre": (it["econ"] or {}).get("profit_acre"),
                    "irrigation_mm": it["water"]["irrigation_mm"], "suitability": it["suitability"],
                    "alternatives": [a["id"] for a in rec["ranked"] if a["id"] != it["id"] and a["sowing"]["status"] != "missed"][:3]}
            break
        if pick:
            slots.append(pick)
            free = dt.date.fromisoformat(pick["harvest"]) + dt.timedelta(days=7)
        else:
            slots.append({"season": season, "empty": True})
    return {"today": today.isoformat(), "slots": slots}
