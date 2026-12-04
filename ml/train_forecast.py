"""
Weather -> yield model: how much a crop's yield in one season moves with THAT season's weather.

Why: the district model learns where crops grow from long-term climate, so a forecast of "+1 °C this March"
barely changes it. This model learns the year-to-year effect, so the 6-month seasonal forecast can change the
expected yield, and through it the ranking.

Data (all public):
  * yields: Govt. of India APY district statistics, crop years 1997-98 .. 2022-23, every district and crop we rank;
  * weather: NASA POWER monthly values for each district and year (fetch_data.py climate_years).

Target: yield anomaly = log(yield) minus the district-crop linear trend (removes technology/variety gains).
Features: anomalies of temperature, rain and sunshine in the months the crop is in the field (whole season,
first two months, last two months), plus the place's normal climate, irrigation share and the crop.
Only quantities the ECMWF SEAS5 forecast provides are used, so training and serving match.

Evaluation (honest): time-forward (train <= 2015, test 2016-2022, trends fitted on training years only) and
leave-districts-out; baselines = "normal year" (zero anomaly) and a ridge regression.

    python agrisense/ml/train_forecast.py
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import train_district as TD

RAW, FEAT, OUT = TD.RAW, TD.FEAT, TD.OUT
FEATURES = ["dT_win", "dT_early", "dT_late", "dP_win", "dP_early", "dS_win",
            "hot35_win", "hot35_late", "hot40_win", "frost_win", "T_norm", "P_norm", "irrigation", "crop_code"]
EXTREMES = ("hot35", "hot40", "frost")  # days Tmax >= 35 C, Tmax >= 40 C, Tmin <= 2 C
SEASON_ROWS = {"Rabi": {"Rabi", "Winter", "Whole Year"}, "Kharif": {"Kharif", "Autumn", "Whole Year"}}
MIN_AREA_HA = 1000
SPLIT_YEAR = 2015


# ---------------------------------------------------------------- weather anomalies for one crop window
def window_calendar(crop: str, start_year: int) -> list[tuple[int, int]]:
    """(year, month 1-12) of each month in the crop's window for the crop year starting in start_year."""
    out, year, prev = [], start_year, None
    for i in TD.WINDOWS[crop]:
        if prev is not None and i < prev:
            year += 1
        out.append((year, i + 1))
        prev = i
    return out


def anomaly_features(months: list[tuple[int, int]], dT: dict, dP: dict, dS: dict, normT: dict, normP: dict,
                     dX: dict | None = None) -> dict:
    """months: window calendar; dT/dP/dS: {(y, m): anomaly}; normT/normP: {m: normal}; dX: {(y, m): {hot35, hot40,
    frost}} anomalies in days. Missing months = normal (0)."""
    dX = dX or {}
    ex = {k: [dX.get(ym, {}).get(k, 0.0) for ym in months] for k in EXTREMES}
    t = [dT.get(ym, 0.0) for ym in months]
    p_anom = [dP.get(ym, 0.0) for ym in months]
    p_norm = [normP[m] for _, m in months]
    s = [dS.get(ym, 0.0) for ym in months]

    def rel(an, no):
        return float(np.clip(sum(an) / max(sum(no), 10.0), -1.0, 3.0))
    return {"dT_win": float(np.mean(t)), "dT_early": float(np.mean(t[:2])), "dT_late": float(np.mean(t[-2:])),
            "dP_win": rel(p_anom, p_norm), "dP_early": rel(p_anom[:2], p_norm[:2]), "dS_win": float(np.mean(s)),
            "hot35_win": float(sum(ex["hot35"])), "hot35_late": float(sum(ex["hot35"][-2:])),
            "hot40_win": float(sum(ex["hot40"])), "frost_win": float(sum(ex["frost"])),
            "T_norm": float(np.mean([normT[m] for _, m in months])), "P_norm": float(sum(p_norm))}


def extreme_anomalies(counts: dict) -> dict:
    """{YYYYMM: [hot35, hot40, frost]} -> {(y, m): {name: days minus that calendar month's mean}}."""
    by_m = {m: [] for m in range(1, 13)}
    for ym, c in counts.items():
        by_m[int(ym[4:])].append(c)
    mean = {m: np.mean(v, axis=0) if v else np.zeros(3) for m, v in by_m.items()}
    return {(int(ym[:4]), int(ym[4:])): {k: float(c[i] - mean[int(ym[4:])][i]) for i, k in enumerate(EXTREMES)}
            for ym, c in counts.items()}


def expected_extremes(quant: dict, month: int, delta_t: float, days: int) -> dict:
    """Expected change in hot-day / frost-night counts when a month is delta_t warmer than normal: the month's
    historical daily Tmax/Tmin distribution (quantiles) is shifted by delta_t (delta method)."""
    q = np.linspace(0, 1, 21)

    def frac_above(vals, thr, shift):
        v = np.asarray(vals) + shift
        return float(1 - np.interp(thr, v, q)) if thr <= v[-1] else 0.0

    def frac_below(vals, thr, shift):
        v = np.asarray(vals) + shift
        return float(np.interp(thr, v, q)) if thr >= v[0] else 0.0
    qm = quant[str(month)]
    out = {}
    for k, thr, fn, key in (("hot35", 35, frac_above, "tx"), ("hot40", 40, frac_above, "tx"), ("frost", 2, frac_below, "tn")):
        out[k] = days * (fn(qm[key], thr, delta_t) - fn(qm[key], thr, 0.0))
    return out


def district_weather(par: dict):
    """From POWER monthly {param: {YYYYMM: v}} -> anomalies {(y,m): v} and normals {m: v} (rain in mm/month)."""
    days = TD.DAYS
    t = {(int(k[:4]), int(k[4:])): v for k, v in par["T2M"].items()}
    p = {(int(k[:4]), int(k[4:])): v * days[int(k[4:]) - 1] for k, v in par["PRECTOTCORR"].items()}
    s = {(int(k[:4]), int(k[4:])): v for k, v in par["ALLSKY_SFC_SW_DWN"].items()}
    nT = {m: float(np.mean([v for (y, mm), v in t.items() if mm == m])) for m in range(1, 13)}
    nP = {m: float(np.mean([v for (y, mm), v in p.items() if mm == m])) for m in range(1, 13)}
    nS = {m: float(np.mean([v for (y, mm), v in s.items() if mm == m])) for m in range(1, 13)}
    return ({k: v - nT[k[1]] for k, v in t.items()}, {k: v - nP[k[1]] for k, v in p.items()},
            {k: v - nS[k[1]] for k, v in s.items()}, nT, nP)


# ---------------------------------------------------------------- dataset
def build_dataset() -> pd.DataFrame:
    apy = pd.read_csv(RAW / "apy_district_1997_2023.csv", low_memory=False)
    apy = apy[(apy.season.str.strip() != "Total") & (apy.area > 0) & (apy.production > 0)]
    apy["season"] = apy.season.str.strip()
    apy["key"] = apy.state_name + "|" + apy.district_name
    apy["cy"] = apy.year.str[:4].astype(int)
    name_to_id = {n: cid for cid, c in TD.KNOW.items() for n in c["apy"]}
    apy = apy[apy.crop_name.isin(name_to_id)].copy()
    apy["crop"] = apy.crop_name.map(name_to_id)
    keep = apy.apply(lambda r: r.season in SEASON_ROWS.get(TD.KNOW[r.crop]["season"], {r.season}), axis=1)
    apy = apy[keep]
    g = apy.groupby(["key", "crop", "cy"]).agg(area=("area", "sum"), prod=("production", "sum")).reset_index()
    g = g[g.area >= MIN_AREA_HA]
    g["logy"] = np.log(g["prod"] / g.area)

    weather = json.loads((RAW / "district_climate_monthly.json").read_text())
    extremes = json.loads((RAW / "district_extremes.json").read_text())
    irr = json.loads((FEAT / "district_irrigation.json").read_text())
    crop_code = {c: i for i, c in enumerate(TD.CROP_IDS)}
    rows = []
    cache = {}
    for r in g.itertuples(index=False):
        if r.key not in weather:
            continue
        if r.key not in extremes:
            continue
        if r.key not in cache:
            cache[r.key] = (*district_weather(weather[r.key]), extreme_anomalies(extremes[r.key]))
        dT, dP, dS, nT, nP, dX = cache[r.key]
        months = window_calendar(r.crop, r.cy)
        if not all(ym in dT for ym in months):
            continue
        rows.append({"key": r.key, "crop": r.crop, "cy": r.cy, "logy": r.logy, "area": r.area,
                     **anomaly_features(months, dT, dP, dS, nT, nP, dX),
                     "irrigation": (irr.get(r.key) or {}).get("irrigation", np.nan), "crop_code": crop_code[r.crop]})
    df = pd.DataFrame(rows)
    # keep district-crop series long enough to fit a trend
    n = df.groupby(["key", "crop"]).cy.transform("count")
    return df[n >= 8].reset_index(drop=True)


def detrend(df: pd.DataFrame, fit_mask: pd.Series) -> pd.Series:
    """log-yield minus a per district-crop linear trend fitted only on rows in fit_mask."""
    out = pd.Series(np.nan, index=df.index)
    for _, idx in df.groupby(["key", "crop"]).groups.items():
        sub = df.loc[idx]
        fit = sub[fit_mask.loc[idx]]
        if len(fit) < 6:
            continue
        b, a = np.polyfit(fit.cy - 2010, fit.logy, 1)
        out.loc[idx] = sub.logy - (a + b * (sub.cy - 2010))
    return out.clip(-0.6, 0.6)


def gbm():
    return HistGradientBoostingRegressor(max_iter=400, learning_rate=0.04, max_leaf_nodes=31, min_samples_leaf=60,
                                         l2_regularization=1.0, categorical_features=[FEATURES.index("crop_code")],
                                         random_state=TD.SEED)


def scores(y, pred) -> dict:
    sse, sse0 = float(np.sum((y - pred) ** 2)), float(np.sum(y ** 2))
    return {"rmse": round(float(np.sqrt(np.mean((y - pred) ** 2))), 4), "skill_vs_normal_year": round(1 - sse / sse0, 4),
            "corr": (round(float(np.corrcoef(y, pred)[0, 1]), 4) if np.std(pred) > 0 else None), "n": int(len(y))}


def sensitivity(model, df: pd.DataFrame, crop: str, feature: str, values) -> list[dict]:
    """Average predicted yield change for a crop when one weather anomaly is set to each value (others normal)."""
    base = df[df.crop == crop].copy()
    if base.empty:
        return []
    for f in ("dT_win", "dT_early", "dT_late", "dP_win", "dP_early", "dS_win", "hot35_win", "hot35_late", "hot40_win",
              "frost_win"):
        base[f] = 0.0
    p0 = model.predict(base[FEATURES])
    out = []
    for v in values:
        x = base.copy()
        x[feature] = v
        if feature.startswith("dT_late") or feature.startswith("dT_early"):
            x["dT_win"] = v / 2  # a warm spell in part of the season also warms the season average
        out.append({"value": v, "yield_change_pct": round(float(np.mean(np.exp(model.predict(x[FEATURES]) - p0)) - 1) * 100, 2)})
    return out


def main():
    df = build_dataset()
    print(f"dataset: {len(df):,} district-crop-years, {df.key.nunique()} districts, {df.crop.nunique()} crops, "
          f"{df.cy.min()}-{df.cy.max()}")
    metrics = {"data": {"rows": int(len(df)), "districts": int(df.key.nunique()), "crops": int(df.crop.nunique()),
                        "years": f"{df.cy.min()}-{df.cy.max() + 1}"}, "features": FEATURES}

    # 1) time-forward: the honest test for a forecast model
    train = df.cy <= SPLIT_YEAR
    y = detrend(df, train)
    ok = y.notna()
    tr, te = ok & train, ok & ~train
    X = df[FEATURES]
    m_gbm = gbm().fit(X[tr], y[tr])
    m_lin = make_pipeline(StandardScaler(), Ridge(alpha=10)).fit(X[tr].drop(columns="crop_code").fillna(0.8), y[tr])
    yt = y[te].values
    tf = {"model": scores(yt, m_gbm.predict(X[te])),
          "ridge": scores(yt, m_lin.predict(X[te].drop(columns="crop_code").fillna(0.8))),
          "normal_year": scores(yt, np.zeros_like(yt))}
    per_crop = {}
    for c in ("wheat", "rice", "maize", "cotton", "mustard", "gram", "bajra", "sugarcane"):
        mk = te & (df.crop == c)
        if mk.sum() >= 100:
            per_crop[c] = scores(y[mk].values, m_gbm.predict(X[mk]))
    pb = te & df.key.str.startswith("Punjab|")
    tf["punjab"] = scores(y[pb].values, m_gbm.predict(X[pb])) if pb.sum() > 30 else None
    metrics["time_forward"] = {"train": f"crop years <= {SPLIT_YEAR}", "test": f"{SPLIT_YEAR + 1}-{df.cy.max()}",
                               **tf, "per_crop": per_crop}
    print("time-forward:", json.dumps(tf))

    yall = detrend(df, pd.Series(True, index=df.index))
    ok = yall.notna()
    w = np.sqrt(df.area / 1000.0)  # big districts have less noisy yields

    # 2) leave whole YEARS out: the standard test for a weather -> yield model (can it explain a season it never saw?)
    oof_y = np.full(len(df), np.nan)
    for tri, tei in GroupKFold(6).split(df[ok], groups=df.cy[ok]):
        idx_tr, idx_te = df[ok].index[tri], df[ok].index[tei]
        oof_y[idx_te] = gbm().fit(X.loc[idx_tr], yall[idx_tr], sample_weight=w[idx_tr]).predict(X.loc[idx_te])
    ly = {"model": scores(yall[ok].values, oof_y[ok.values]), "normal_year": scores(yall[ok].values, np.zeros(ok.sum()))}
    pbk = ok & df.key.str.startswith("Punjab|")
    ly["punjab"] = scores(yall[pbk].values, oof_y[pbk.values])
    ly["per_crop"] = {c: scores(yall[ok & (df.crop == c)].values, oof_y[(ok & (df.crop == c)).values])
                      for c in ("wheat", "rice", "maize", "cotton", "mustard", "gram", "bajra", "sugarcane", "moong")
                      if (ok & (df.crop == c)).sum() >= 200}
    metrics["leave_years_out"] = ly
    # per-crop calibration: how much of the model's predicted swing actually showed up in unseen years
    # (least-squares slope through the origin, clipped to 0..1). Where a crop showed no skill, the forecast
    # is not allowed to move its yield.
    def slope(mask):
        pr, yy = oof_y[mask.values], yall[mask].values
        return float(np.clip(np.sum(pr * yy) / max(np.sum(pr * pr), 1e-9), 0, 1))
    calib = {"_all": round(slope(ok), 3)}
    for c in df.crop.unique():
        mk = ok & (df.crop == c)
        calib[c] = round(slope(mk), 3) if mk.sum() >= 300 else calib["_all"]
    # Punjab separately: irrigated districts may respond differently; used where it has enough rows
    pbm = ok & df.key.str.startswith("Punjab|")
    calib["punjab"] = {c: round(slope(pbm & (df.crop == c)), 3) for c in df[pbm].crop.unique()
                       if (pbm & (df.crop == c)).sum() >= 150}
    metrics["calibration"] = calib
    print("  calibration slope per crop:", calib)
    print("leave-years-out:", json.dumps({k: v for k, v in ly.items() if k != "per_crop"}))
    print("  per crop:", {c: (v["skill_vs_normal_year"], v["corr"]) for c, v in ly["per_crop"].items()})

    # 3) leave districts out (full-period trend)
    oof = np.full(len(df), np.nan)
    for tri, tei in GroupKFold(5).split(df[ok], groups=df.key[ok]):
        idx_tr, idx_te = df[ok].index[tri], df[ok].index[tei]
        oof[idx_te] = gbm().fit(X.loc[idx_tr], yall[idx_tr], sample_weight=w[idx_tr]).predict(X.loc[idx_te])
    metrics["leave_districts_out"] = {"model": scores(yall[ok].values, oof[ok.values]),
                                      "normal_year": scores(yall[ok].values, np.zeros(ok.sum()))}
    print("leave-districts-out:", json.dumps(metrics["leave_districts_out"]))

    # 3) final model on all years + what it learned (checked against agronomy)
    final = gbm().fit(X[ok], yall[ok], sample_weight=w[ok])
    resid_sd = float(np.std(yall[ok].values - final.predict(X[ok])))
    metrics["learned"] = {
        "wheat_late_season_temp": sensitivity(final, df[ok], "wheat", "dT_late", [-1.5, -1, -0.5, 0, 0.5, 1, 1.5, 2]),
        "rice_season_rain": sensitivity(final, df[ok], "rice", "dP_win", [-0.4, -0.2, 0, 0.2, 0.4]),
        "bajra_season_rain": sensitivity(final, df[ok], "bajra", "dP_win", [-0.4, -0.2, 0, 0.2, 0.4]),
        "mustard_season_temp": sensitivity(final, df[ok], "mustard", "dT_win", [-1, -0.5, 0, 0.5, 1, 1.5]),
    }
    print("wheat, late-season temperature:", metrics["learned"]["wheat_late_season_temp"])
    metrics["learned"]["wheat_late_hot_days"] = sensitivity(final, df[ok], "wheat", "hot35_late", [0, 2, 4, 6, 8, 10])
    print("wheat, extra hot days (>=35 C) in last two months:", metrics["learned"]["wheat_late_hot_days"])
    joblib.dump({"model": final, "features": FEATURES, "crop_ids": TD.CROP_IDS, "resid_sd": resid_sd, "calibration": calib,
                 "skill": metrics["leave_years_out"]["model"]["skill_vs_normal_year"]}, OUT / "forecast_model.joblib")
    (OUT / "forecast_metrics.json").write_text(json.dumps(metrics, indent=1))
    print("saved forecast_model.joblib")


if __name__ == "__main__":
    main()
