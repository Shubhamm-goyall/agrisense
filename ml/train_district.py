"""
AgriSense district model — an honest baseline trained on Government of India statistics.

Question the model answers
    "Given a location's climate, soil and irrigation, which crops are established farming
     practice there, and what yield do they reach?"

Data (all public, fetched by fetch_data.py)
    * Area-Production-Yield (APY), Directorate of Economics & Statistics, 1997-2023, 737 districts
    * NASA POWER 30-year monthly climatology at each district location
    * ISRIC SoilGrids 2.0 (0-30 cm) at each district location
    * ICRISAT district panel (gross irrigated / gross cropped area), 1990-2015
    * PAU sowing calendar (knowledge/crops.json) -> the months each crop actually occupies the field

Targets (per district x crop, 2012-13 to 2022-23)
    established = crop occupies >= 1% of the district's gross cropped area (classification)
    yield       = median yield in years it was grown, t/ha (paddy and seed-cotton equivalents)

Evaluation is grouped by district (5 folds): every score is on districts the model never saw.
Baselines: national crop prevalence and same-state prevalence (computed out-of-fold).

Run:  python agrisense/ml/train_district.py
"""
from __future__ import annotations

import difflib
import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
RAW, FEAT, OUT = ROOT / "data" / "raw", ROOT / "data" / "features", ROOT / "ml" / "artifacts"
OUT.mkdir(parents=True, exist_ok=True)
KNOW = json.loads((ROOT / "knowledge" / "crops.json").read_text())["crops"]
CROP_IDS = list(KNOW)
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
FIRST_YEAR = "2012"
SHARE_THRESHOLD = 0.01
SEED = 42
# APY reports cotton lint in 170 kg bales/ha and milled rice; MSP is for kapas and paddy.
YIELD_CONVERT = {"cotton": 0.17 / 0.34, "rice": 1 / 0.67}


def norm(x: str) -> str:
    import unicodedata
    x = unicodedata.normalize("NFKD", str(x)).encode("ascii", "ignore").decode()
    return "".join(ch for ch in x.lower() if ch.isalpha())


# ---------------------------------------------------------------- targets from APY
def build_targets() -> pd.DataFrame:
    apy = pd.read_csv(RAW / "apy_district_1997_2023.csv")
    apy = apy[(apy.year >= FIRST_YEAR) & (apy.season.str.strip() != "Total") & (apy.area > 0)]
    apy["key"] = apy.state_name + "|" + apy.district_name
    gross = apy.groupby(["key", "year"]).area.sum().groupby("key").mean().rename("gross_ha")

    name_to_id = {n: cid for cid, c in KNOW.items() for n in c["apy"]}
    a = apy[apy.crop_name.isin(name_to_id)].copy()
    a["crop"] = a.crop_name.map(name_to_id)
    yearly = a.groupby(["key", "crop", "year"]).agg(area=("area", "sum"), prod=("production", "sum")).reset_index()
    yearly["yield"] = np.where(yearly.area > 0, yearly["prod"] / yearly.area, np.nan)
    n_years = apy.groupby("key").year.nunique().rename("n_years")
    agg = yearly.groupby(["key", "crop"]).agg(area_sum=("area", "sum"),
                                               yield_med=("yield", "median")).reset_index()
    full = pd.MultiIndex.from_product([gross.index, CROP_IDS], names=["key", "crop"]).to_frame(index=False)
    t = full.merge(agg, on=["key", "crop"], how="left").merge(gross.reset_index(), on="key").merge(
        n_years.reset_index(), on="key")
    t["area_mean"] = t.area_sum.fillna(0) / t.n_years
    t["share"] = t.area_mean / t.gross_ha
    t["established"] = (t.share >= SHARE_THRESHOLD).astype(int)
    t["yield_t_ha"] = t.yield_med * t.crop.map(YIELD_CONVERT).fillna(1.0)
    t.loc[(t.yield_t_ha <= 0) | (t.share < 0.002), "yield_t_ha"] = np.nan  # yields from token areas are noise
    t["state"] = t.key.str.split("|").str[0]
    return t


# ---------------------------------------------------------------- features
def crop_window(crop: str) -> list[int]:
    c = KNOW[crop]
    days = sum(c["stages"]) if crop != "sugarcane" else 330
    months, m, left = [], c["sow_month"] - 1, days
    while left > 0:
        months.append(m % 12)
        left -= DAYS[m % 12]
        m += 1
    return months


WINDOWS = {c: crop_window(c) for c in CROP_IDS}


def climate_features(clim: dict, crop: str) -> dict:
    """Climate the crop would experience between sowing and harvest, plus annual context."""
    w = WINDOWS[crop]
    t, tx, tn = clim["T2M"], clim["T2M_MAX"], clim["T2M_MIN"]
    pr, rh, sw = clim["PRECTOTCORR"], clim["RH2M"], clim["ALLSKY_SFC_SW_DWN"]
    rain = [pr[MONTHS[i]] * DAYS[i] for i in range(12)]
    return {
        "win_temp": float(np.mean([t[MONTHS[i]] for i in w])),
        "win_tmax": float(max(tx[MONTHS[i]] for i in w)),
        "win_tmin": float(min(tn[MONTHS[i]] for i in w)),
        "win_rain": float(sum(rain[i] for i in w)),
        "win_rh": float(np.mean([rh[MONTHS[i]] for i in w])),
        "win_solar": float(np.mean([sw[MONTHS[i]] for i in w])),
        "win_months": len(w),
        "ann_temp": float(t["ANN"]),
        "ann_rain": float(sum(rain)),
        "monsoon_share": float(sum(rain[5:9]) / max(1.0, sum(rain))),
        "coldest": float(min(t[m] for m in MONTHS)),
        "hottest": float(max(t[m] for m in MONTHS)),
    }


SOIL_KEYS = ["phh2o", "soc", "nitrogen", "clay", "sand", "silt", "cec", "bdod"]


def irrigation_ratio() -> dict:
    """Gross irrigated / gross cropped area, mean 2005-2015, from the ICRISAT district panel."""
    ic = pd.read_excel(RAW / "icrisat_district_panel_1990_2015.xls")
    ic = ic[ic.Year >= 2005]
    ic["ratio"] = (ic["GROSS IRRIGATED AREA (1000 ha)"] / ic["GROSS CROPPED AREA (1000 ha)"]).clip(0, 1)
    r = ic.groupby(["State Name", "Dist Name"]).ratio.mean().dropna().reset_index()
    by_state: dict[str, dict[str, float]] = {}
    for row in r.itertuples():
        by_state.setdefault(norm(row[1]), {})[norm(row[2])] = row.ratio
    return by_state


STATE_ALIAS = {"odisha": "orissa", "telangana": "andhrapradesh", "uttarakhand": "uttarakhand"}


def match_irrigation(key: str, table: dict) -> float | None:
    st, di = key.split("|")
    s = table.get(STATE_ALIAS.get(norm(st), norm(st))) or table.get(norm(st))
    if not s:
        return None
    d = norm(di.split("(")[0])
    if d in s:
        return s[d]
    close = difflib.get_close_matches(d, list(s), n=1, cutoff=0.8)
    return s[close[0]] if close else None


FEATURES_CLIMATE = ["win_temp", "win_tmax", "win_tmin", "win_rain", "win_rh", "win_solar", "win_months",
                    "ann_temp", "ann_rain", "monsoon_share", "coldest", "hottest"]
FEATURES_SOIL = SOIL_KEYS
FEATURES = FEATURES_CLIMATE + FEATURES_SOIL + ["irrigation", "crop_code"]


def build_frame() -> pd.DataFrame:
    t = build_targets()
    clim = json.loads((FEAT / "district_climate.json").read_text())
    soil = json.loads((FEAT / "district_soil.json").read_text())
    irr_table = irrigation_ratio()
    irr = {k: match_irrigation(k, irr_table) for k in t.key.unique()}
    rows = []
    for r in t.itertuples():
        c, s = clim.get(r.key), soil.get(r.key)
        if not c or not s:
            continue
        rows.append({"key": r.key, "state": r.state, "crop": r.crop, "established": r.established,
                     "share": r.share, "yield_t_ha": r.yield_t_ha, **climate_features(c, r.crop),
                     **{k: s.get(k, np.nan) for k in SOIL_KEYS}, "irrigation": irr.get(r.key),
                     "crop_code": CROP_IDS.index(r.crop)})
    df = pd.DataFrame(rows)
    print(f"frame: {df.key.nunique()} districts x {df.crop.nunique()} crops = {len(df)} rows; "
          f"irrigation matched for {df.drop_duplicates('key').irrigation.notna().mean():.0%} of districts")
    return df


# ---------------------------------------------------------------- evaluation helpers
def oof_state_prior(train: pd.DataFrame, test: pd.DataFrame, col: str, fallback: pd.Series) -> np.ndarray:
    """Mean of `col` for the same crop among *training* districts of the same state."""
    m = train.groupby(["state", "crop"])[col].mean()
    keys = list(zip(test.state, test.crop))
    return np.array([m.get(k, fallback.get(c, np.nan)) for k, c in zip(keys, test.crop)])


def ranking_metrics(df: pd.DataFrame, score_col: str) -> dict:
    """Per held-out district: are the crops it actually grows ranked at the top?"""
    p3, top1 = [], []
    for _, g in df.groupby("key"):
        if g.established.sum() == 0:
            continue
        g = g.sort_values(score_col, ascending=False)
        k = min(3, int(g.established.sum()))
        p3.append(g.established.iloc[:k].mean())
        top1.append(g.crop.iloc[0] == g.loc[g.share.idxmax(), "crop"])
    return {"precision_at_3": float(np.mean(p3)), "top1_is_main_crop": float(np.mean(top1))}


def clf_metrics(df: pd.DataFrame, col: str) -> dict:
    return {"roc_auc": float(roc_auc_score(df.established, df[col])),
            "avg_precision": float(average_precision_score(df.established, df[col])),
            **ranking_metrics(df, col)}


def make_clf():
    return HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05, max_leaf_nodes=31,
                                          l2_regularization=1.0, categorical_features=[FEATURES.index("crop_code")],
                                          random_state=SEED)


def make_reg():
    return HistGradientBoostingRegressor(max_iter=400, learning_rate=0.05, max_leaf_nodes=31, l2_regularization=1.0,
                                         categorical_features=[FEATURES.index("crop_code")], random_state=SEED)


# ---------------------------------------------------------------- main
def main():
    t0 = time.time()
    df = build_frame()
    groups = df.key
    gkf = GroupKFold(n_splits=5)
    oof = df[["key", "state", "crop", "established", "share", "yield_t_ha"]].copy()
    for c in ["national", "state_prior", "logistic", "model", "model_state"]:
        oof[c] = np.nan
    yoof = df[["key", "state", "crop", "yield_t_ha"]].copy()
    for c in ["y_national", "y_state", "y_model", "y_model_state"]:
        yoof[c] = np.nan

    FEAT_STATE = FEATURES + ["state_prior"]
    for fold, (tr, te) in enumerate(gkf.split(df, groups=groups)):
        a, b = df.iloc[tr], df.iloc[te]
        nat = a.groupby("crop").established.mean()
        oof.loc[b.index, "national"] = b.crop.map(nat).values
        sp_tr = np.zeros(len(a))
        # state prior for training rows must itself be out-of-district to avoid leakage
        for _, (itr, ite) in enumerate(GroupKFold(n_splits=4).split(a, groups=a.key)):
            sp_tr[ite] = oof_state_prior(a.iloc[itr], a.iloc[ite], "established", nat)
        sp_te = oof_state_prior(a, b, "established", nat)
        oof.loc[b.index, "state_prior"] = sp_te

        lr = make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000, C=0.5))
        Xa = pd.get_dummies(a[FEATURES].fillna(a[FEATURES].median()), columns=["crop_code"]).astype(float)
        Xb = pd.get_dummies(b[FEATURES].fillna(a[FEATURES].median()), columns=["crop_code"]).astype(float)
        Xb = Xb.reindex(columns=Xa.columns, fill_value=0)
        oof.loc[b.index, "logistic"] = lr.fit(Xa, a.established).predict_proba(Xb)[:, 1]

        m = make_clf().fit(a[FEATURES], a.established)
        oof.loc[b.index, "model"] = m.predict_proba(b[FEATURES])[:, 1]
        a2, b2 = a.assign(state_prior=sp_tr), b.assign(state_prior=sp_te)
        m2 = HistGradientBoostingClassifier(**{**make_clf().get_params()}).fit(a2[FEAT_STATE], a2.established)
        oof.loc[b.index, "model_state"] = m2.predict_proba(b2[FEAT_STATE])[:, 1]

        # yield (only where the crop is actually grown)
        ya, yb = a[a.yield_t_ha.notna()], b[b.yield_t_ha.notna()]
        nat_y = ya.groupby("crop").yield_t_ha.median()
        yoof.loc[yb.index, "y_national"] = yb.crop.map(nat_y).values
        yoof.loc[yb.index, "y_state"] = oof_state_prior(ya, yb, "yield_t_ha", nat_y)
        r = make_reg().fit(ya[FEATURES], np.log(ya.yield_t_ha))
        yoof.loc[yb.index, "y_model"] = np.exp(r.predict(yb[FEATURES]))
        ysp_tr = np.zeros(len(ya))
        for itr, ite in GroupKFold(n_splits=4).split(ya, groups=ya.key):
            ysp_tr[ite] = oof_state_prior(ya.iloc[itr], ya.iloc[ite], "yield_t_ha", nat_y)
        r2 = HistGradientBoostingRegressor(**make_reg().get_params()).fit(
            ya.assign(state_prior=ysp_tr)[FEAT_STATE], np.log(ya.yield_t_ha))
        yoof.loc[yb.index, "y_model_state"] = np.exp(r2.predict(yb.assign(
            state_prior=oof_state_prior(ya, yb, "yield_t_ha", nat_y))[FEAT_STATE]))
        print(f"  fold {fold + 1}/5 done ({time.time() - t0:.0f}s)", flush=True)

    names = {"national": "National prevalence (baseline)", "state_prior": "Same-state prevalence (baseline)",
             "logistic": "Logistic regression", "model": "Gradient boosting · agro-climate only",
             "model_state": "Gradient boosting · agro-climate + state prior"}
    pb = oof[oof.state == "Punjab"]
    clf_board = [{"model": names[c], "id": c, **clf_metrics(oof, c), "punjab": clf_metrics(pb, c)} for c in names]
    for r in clf_board:
        print(f"  {r['model']:<48} AUC {r['roc_auc']:.3f}  AP {r['avg_precision']:.3f}  P@3 {r['precision_at_3']:.3f}"
              f"  | Punjab P@3 {r['punjab']['precision_at_3']:.3f} top1 {r['punjab']['top1_is_main_crop']:.2f}")

    yv = yoof[yoof.yield_t_ha.notna()]

    def yscore(d, col):
        e = (d[col] - d.yield_t_ha).abs() / d.yield_t_ha
        return {"mape": float(e.median()), "within_20pct": float((e <= 0.2).mean())}
    ynames = {"y_national": "National crop median (baseline)", "y_state": "Same-state median (baseline)",
              "y_model": "Gradient boosting · agro-climate only", "y_model_state": "Gradient boosting + state prior"}
    reg_board = [{"model": ynames[c], "id": c, **yscore(yv, c), "punjab": yscore(yv[yv.state == "Punjab"], c)} for c in ynames]
    for r in reg_board:
        print(f"  {r['model']:<40} median APE {r['mape']:.3f}  within20% {r['within_20pct']:.2f}"
              f"  | Punjab median APE {r['punjab']['mape']:.3f}")

    best_clf = max(clf_board[2:], key=lambda r: r["avg_precision"])["id"]
    best_reg = min(reg_board[2:], key=lambda r: r["mape"])["id"]
    use_state = {"clf": best_clf == "model_state", "reg": best_reg == "y_model_state"}

    # residual spread per crop -> honest yield interval (10th-90th pct of out-of-fold ratio)
    yv = yv.assign(ratio=yv.yield_t_ha / yv[best_reg])
    bands = yv.groupby("crop").ratio.quantile([0.1, 0.9]).unstack().rename(columns={0.1: "lo", 0.9: "hi"})

    # ---- final fit on all districts
    nat = df.groupby("crop").established.mean()
    sp_all = np.zeros(len(df))
    for itr, ite in GroupKFold(n_splits=5).split(df, groups=df.key):
        sp_all[ite] = oof_state_prior(df.iloc[itr], df.iloc[ite], "established", nat)
    feats_c = FEAT_STATE if use_state["clf"] else FEATURES
    clf = HistGradientBoostingClassifier(**make_clf().get_params()).fit(df.assign(state_prior=sp_all)[feats_c], df.established)
    # always keep the agro-climate-only model too: "does the land suit it?" vs "is it common here?"
    clf_agro = make_clf().fit(df[FEATURES], df.established)
    dy = df[df.yield_t_ha.notna()]
    nat_y = dy.groupby("crop").yield_t_ha.median()
    ysp_all = np.zeros(len(dy))
    for itr, ite in GroupKFold(n_splits=5).split(dy, groups=dy.key):
        ysp_all[ite] = oof_state_prior(dy.iloc[itr], dy.iloc[ite], "yield_t_ha", nat_y)
    feats_r = FEAT_STATE if use_state["reg"] else FEATURES
    reg = HistGradientBoostingRegressor(**make_reg().get_params()).fit(dy.assign(state_prior=ysp_all)[feats_r], np.log(dy.yield_t_ha))

    state_prior = {f"{s}|{c}": float(v) for (s, c), v in df.groupby(["state", "crop"]).established.mean().items()}
    state_yield = {f"{s}|{c}": float(v) for (s, c), v in dy.groupby(["state", "crop"]).yield_t_ha.median().items()}
    background = df[FEATURES].sample(100, random_state=SEED).reset_index(drop=True)  # for SHAP
    joblib.dump({"clf": clf, "clf_agro": clf_agro, "reg": reg, "background": background, "features_clf": feats_c, "features_reg": feats_r, "crop_ids": CROP_IDS,
                 "windows": WINDOWS, "national_prior": nat.to_dict(), "national_yield": nat_y.to_dict(),
                 "state_prior": state_prior, "state_yield": state_yield, "bands": bands.to_dict("index")},
                OUT / "district_model.joblib", compress=3)

    # Punjab view of the truth for the UI (what each district really grows)
    pun = df[df.state == "Punjab"].pivot_table(index="key", columns="crop", values="share").fillna(0)
    punjab_mix = {k.split("|")[1]: {c: round(v, 4) for c, v in row.items() if v >= 0.002} for k, row in pun.iterrows()}

    metrics = {
        "trained_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "data": {"districts": int(df.key.nunique()), "states": int(df.state.nunique()), "crops": len(CROP_IDS),
                 "rows": int(len(df)), "positives": int(df.established.sum()), "years": f"{FIRST_YEAR}-13 to 2022-23",
                 "punjab_districts": int(pb.key.nunique()), "threshold": SHARE_THRESHOLD,
                 "yield_rows": int(df.yield_t_ha.notna().sum())},
        "classification": clf_board, "yield": reg_board, "selected": {"clf": best_clf, "reg": best_reg},
        "features": feats_c,
        "yield_bands": bands.round(3).to_dict("index"),
        "punjab_mix": punjab_mix,
        "per_crop_auc": {c: float(roc_auc_score(g.established, g[best_clf])) for c, g in oof.groupby("crop")
                         if g.established.nunique() == 2},
    }
    (OUT / "district_metrics.json").write_text(json.dumps(metrics, indent=1))
    oof.to_csv(OUT / "district_oof_predictions.csv", index=False)
    print(f"selected: {best_clf} / {best_reg}  ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
