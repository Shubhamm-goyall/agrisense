"""
AgriSense district model — deeper evaluation (run after train_district.py).

Experiments, all with 5-fold cross-validation grouped by district:
  1. Ablation        which feature groups carry the signal (climate / soil / irrigation)
  2. Calibration     are predicted probabilities honest? reliability bins, Brier score, ECE
  3. Time transfer   train on 2012-17 practice, test on 2018-23 practice (unseen districts)
  4. SHAP            global mean |SHAP| per feature for the served agro-climate model

Writes ml/artifacts/district_experiments.json (rendered on the Model Lab page).
Run:  python agrisense/ml/evaluate_district.py
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold

import train_district as TD

OUT = TD.OUT
SEED = TD.SEED

GROUPS = {
    "Climate only": TD.FEATURES_CLIMATE,
    "Soil only": TD.FEATURES_SOIL,
    "Irrigation only": ["irrigation"],
    "Climate + soil": TD.FEATURES_CLIMATE + TD.FEATURES_SOIL,
    "Climate + irrigation": TD.FEATURES_CLIMATE + ["irrigation"],
    "All agro-climate features": TD.FEATURES_CLIMATE + TD.FEATURES_SOIL + ["irrigation"],
}


def _clf(features):
    from sklearn.ensemble import HistGradientBoostingClassifier
    feats = features + ["crop_code"]
    return HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05, max_leaf_nodes=31, l2_regularization=1.0,
                                          categorical_features=[feats.index("crop_code")], random_state=SEED), feats


def _cv_scores(df: pd.DataFrame, features: list[str], label="established") -> dict:
    oof = np.zeros(len(df))
    for tr, te in GroupKFold(n_splits=5).split(df, groups=df.key):
        m, feats = _clf(features)
        m.fit(df.iloc[tr][feats], df.iloc[tr][label])
        oof[te] = m.predict_proba(df.iloc[te][feats])[:, 1]
    d = df.assign(score=oof)
    return {"roc_auc": float(roc_auc_score(d[label], d.score)),
            "avg_precision": float(average_precision_score(d[label], d.score)),
            **TD.ranking_metrics(d.assign(established=d[label]), "score")}


def ablation(df):
    rows = []
    for name, feats in GROUPS.items():
        t = time.time()
        r = _cv_scores(df, feats)
        rows.append({"group": name, "n_features": len(feats), **r})
        print(f"  ablation {name:<28} AUC {r['roc_auc']:.3f}  AP {r['avg_precision']:.3f}  P@3 {r['precision_at_3']:.3f}"
              f"  ({time.time() - t:.0f}s)", flush=True)
    return rows


def calibration():
    oof = pd.read_csv(OUT / "district_oof_predictions.csv")
    metrics = json.loads((OUT / "district_metrics.json").read_text())
    col = metrics["selected"]["clf"]
    y, p = oof.established.values, oof[col].values
    bins = np.linspace(0, 1, 11)
    idx = np.clip(np.digitize(p, bins) - 1, 0, 9)
    rel, ece = [], 0.0
    for b in range(10):
        m = idx == b
        if m.sum() == 0:
            continue
        conf, acc = float(p[m].mean()), float(y[m].mean())
        rel.append({"bin": b, "predicted": conf, "observed": acc, "n": int(m.sum())})
        ece += m.mean() * abs(conf - acc)
    base = float(y.mean())
    out = {"model": col, "brier": float(brier_score_loss(y, p)),
           "brier_baseline": float(brier_score_loss(y, np.full_like(p, base, dtype=float))),
           "ece": float(ece), "reliability": rel}
    print(f"  calibration Brier {out['brier']:.3f} (baseline {out['brier_baseline']:.3f})  ECE {out['ece']:.3f}")
    return out


def _labels(first: str, last: str) -> pd.DataFrame:
    """Same rule as train_district.build_targets, restricted to a year window."""
    old = TD.FIRST_YEAR
    apy = pd.read_csv(TD.RAW / "apy_district_1997_2023.csv")
    apy = apy[(apy.year >= first) & (apy.year < last) & (apy.season.str.strip() != "Total") & (apy.area > 0)]
    apy["key"] = apy.state_name + "|" + apy.district_name
    gross = apy.groupby(["key", "year"]).area.sum().groupby("key").mean()
    n_years = apy.groupby("key").year.nunique()
    name_to_id = {n: cid for cid, c in TD.KNOW.items() for n in c["apy"]}
    a = apy[apy.crop_name.isin(name_to_id)].assign(crop=lambda x: x.crop_name.map(name_to_id))
    area = a.groupby(["key", "crop"]).area.sum().reset_index()
    area["share"] = area.apply(lambda r: r.area / n_years[r.key] / gross[r.key], axis=1)
    TD.FIRST_YEAR = old
    return area.set_index(["key", "crop"]).share


def time_transfer(df):
    early, late = _labels("2012", "2018"), _labels("2018", "2024")
    d = df.copy()
    d["early"] = [int(early.get((k, c), 0) >= TD.SHARE_THRESHOLD) for k, c in zip(d.key, d.crop)]
    d["late"] = [int(late.get((k, c), 0) >= TD.SHARE_THRESHOLD) for k, c in zip(d.key, d.crop)]
    feats = GROUPS["All agro-climate features"]
    oof = np.zeros(len(d))
    for tr, te in GroupKFold(n_splits=5).split(d, groups=d.key):
        m, f = _clf(feats)
        m.fit(d.iloc[tr][f], d.iloc[tr].early)          # learn from 2012-17 practice
        oof[te] = m.predict_proba(d.iloc[te][f])[:, 1]  # score unseen districts
    persistence = d.early.values                         # baseline: "nothing changes"
    out = {
        "train_period": "2012-13 to 2017-18", "test_period": "2018-19 to 2023-24",
        "model_auc_on_late": float(roc_auc_score(d.late, oof)),
        "model_ap_on_late": float(average_precision_score(d.late, oof)),
        "label_change_rate": float((d.early != d.late).mean()),
        "persistence_accuracy": float((persistence == d.late).mean()),
        "note": "Persistence uses the district's own early labels, so it is an upper bound the model (which never saw the district) is not expected to reach.",
    }
    print(f"  time transfer AUC on later period {out['model_auc_on_late']:.3f}; labels changed for {out['label_change_rate']:.1%} of pairs")
    return out


def shap_global(df):
    """Permutation SHAP (additive by construction) on a 300-row sample; checks additivity explicitly."""
    import joblib
    from explain import logit_fn, shap_values
    b = joblib.load(OUT / "district_model.joblib")
    X = df[TD.FEATURES].sample(300, random_state=SEED)
    sv, base = shap_values(b["clf_agro"], b["background"], TD.FEATURES, X)
    err = float(np.abs(base + sv.sum(1) - logit_fn(b["clf_agro"], TD.FEATURES)(X.values)).max())
    imp = np.abs(sv).mean(axis=0)
    rows = sorted([{"feature": f, "mean_abs_shap": float(v)} for f, v in zip(TD.FEATURES, imp)], key=lambda r: -r["mean_abs_shap"])
    print(f"  shap additivity max error {err:.2e}; top:", [(r["feature"], round(r["mean_abs_shap"], 3)) for r in rows[:6]])
    return {"method": "permutation SHAP on log-odds, 100-row background", "additivity_max_error": err, "features": rows}


def main():
    t0 = time.time()
    df = TD.build_frame()
    res = {"ablation": ablation(df), "calibration": calibration(), "time_transfer": time_transfer(df),
           "shap_global": shap_global(df), "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    (OUT / "district_experiments.json").write_text(json.dumps(res, indent=1))
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
