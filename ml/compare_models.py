"""
Model comparison and hyperparameter selection for the AgriSense district model (report, Chapter 5).

Same data and the same leakage rules as train_district.py:
  * every score is out-of-district (GroupKFold by district, 5 folds, identical folds for every model)
  * hyperparameters are chosen by an inner GroupKFold (3 folds) on the training districts only,
    so the outer score is never used to pick a setting (nested cross-validation)

Classification: "is this crop established farming practice in this district?"
Regression:     "median yield of the crop where it is grown" (log target, scored as absolute % error)

Writes ml/artifacts/model_comparison.json. Does not touch the served model.
Run:  python agrisense/ml/compare_models.py
"""
from __future__ import annotations

import itertools
import json
import time
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import (HistGradientBoostingClassifier, HistGradientBoostingRegressor, RandomForestClassifier,
                              RandomForestRegressor)
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.neighbors import KNeighborsClassifier, KNeighborsRegressor
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from train_district import FEATURES, OUT, SEED, build_frame, oof_state_prior, ranking_metrics

warnings.filterwarnings("ignore")
CAT = FEATURES.index("crop_code")


# ------------------------------------------------------------------ model families and their grids
def X_dense(a: pd.DataFrame, b: pd.DataFrame):
    """One-hot crop + median-imputed numeric features (for models that need dense, scaled input)."""
    med = a[FEATURES].median()
    xa = pd.get_dummies(a[FEATURES].fillna(med), columns=["crop_code"]).astype(float)
    xb = pd.get_dummies(b[FEATURES].fillna(med), columns=["crop_code"]).astype(float).reindex(columns=xa.columns, fill_value=0)
    return xa, xb


def X_tree(a, b):
    med = a[FEATURES].median()
    return a[FEATURES].fillna(med), b[FEATURES].fillna(med)


def X_hgb(a, b):
    return a[FEATURES], b[FEATURES]  # handles missing values and the categorical crop natively


CLF = {
    "Logistic regression": (lambda p: make_pipeline(StandardScaler(), LogisticRegression(max_iter=4000, C=p["C"])),
                            X_dense, {"C": [0.05, 0.5, 5.0]}),
    "k-nearest neighbours": (lambda p: make_pipeline(StandardScaler(), KNeighborsClassifier(n_neighbors=p["k"], weights="distance")),
                             X_dense, {"k": [15, 31, 61]}),
    "Multilayer perceptron": (lambda p: make_pipeline(StandardScaler(), MLPClassifier(hidden_layer_sizes=p["h"], alpha=p["alpha"],
                              max_iter=400, early_stopping=True, random_state=SEED)),
                              X_dense, {"h": [(64,), (128, 64)], "alpha": [1e-4, 1e-2]}),
    "Random forest": (lambda p: RandomForestClassifier(n_estimators=300, max_depth=p["depth"], min_samples_leaf=p["leaf"],
                                                       n_jobs=-1, random_state=SEED),
                      X_tree, {"depth": [12, None], "leaf": [1, 5]}),
    "Gradient boosting (histogram)": (lambda p: HistGradientBoostingClassifier(max_iter=400, learning_rate=p["lr"],
                                      max_leaf_nodes=p["leaves"], l2_regularization=p["l2"], categorical_features=[CAT],
                                      random_state=SEED),
                                      X_hgb, {"lr": [0.03, 0.05, 0.1], "leaves": [15, 31, 63], "l2": [0.0, 1.0]}),
}
REG = {
    "Ridge regression": (lambda p: make_pipeline(StandardScaler(), Ridge(alpha=p["alpha"])), X_dense, {"alpha": [0.1, 1.0, 10.0]}),
    "k-nearest neighbours": (lambda p: make_pipeline(StandardScaler(), KNeighborsRegressor(n_neighbors=p["k"], weights="distance")),
                             X_dense, {"k": [5, 15, 31]}),
    "Random forest": (lambda p: RandomForestRegressor(n_estimators=300, max_depth=p["depth"], min_samples_leaf=p["leaf"],
                                                      n_jobs=-1, random_state=SEED),
                      X_tree, {"depth": [12, None], "leaf": [1, 5]}),
    "Gradient boosting (histogram)": (lambda p: HistGradientBoostingRegressor(max_iter=400, learning_rate=p["lr"],
                                      max_leaf_nodes=p["leaves"], l2_regularization=p["l2"], categorical_features=[CAT],
                                      random_state=SEED),
                                      X_hgb, {"lr": [0.03, 0.05, 0.1], "leaves": [15, 31, 63], "l2": [0.0, 1.0]}),
}


def grid(space: dict) -> list[dict]:
    keys = list(space)
    return [dict(zip(keys, v)) for v in itertools.product(*(space[k] for k in keys))]


def ape(y, p):
    return np.abs(p - y) / y


# ------------------------------------------------------------------ nested CV
def inner_select(kind, make, featurize, space, a: pd.DataFrame):
    """Pick hyperparameters on training districts only (3 inner folds). Returns best params + all scores."""
    scores = []
    inner = list(GroupKFold(n_splits=3).split(a, groups=a.key))
    for p in grid(space):
        vals = []
        for itr, ite in inner:
            x, y = a.iloc[itr], a.iloc[ite]
            xa, xb = featurize(x, y)
            if kind == "clf":
                pr = make(p).fit(xa, x.established).predict_proba(xb)[:, 1]
                vals.append(average_precision_score(y.established, pr))
            else:
                pr = np.exp(make(p).fit(xa, np.log(x.yield_t_ha)).predict(xb))
                vals.append(-float(np.median(ape(y.yield_t_ha.values, pr))))
        scores.append({"params": {k: (list(v) if isinstance(v, tuple) else v) for k, v in p.items()}, "inner": float(np.mean(vals))})
    best = max(scores, key=lambda s: s["inner"])
    return {k: (tuple(v) if isinstance(v, list) else v) for k, v in best["params"].items()}, scores


def run(kind: str, df: pd.DataFrame, models: dict) -> dict:
    data = df if kind == "clf" else df[df.yield_t_ha.notna()]
    folds = list(GroupKFold(n_splits=5).split(data, groups=data.key))
    out = {}
    oof = data[["key", "state", "crop", "established", "share", "yield_t_ha"]].copy()
    # baselines (no tuning)
    for fold, (tr, te) in enumerate(folds):
        a, b = data.iloc[tr], data.iloc[te]
        col = "established" if kind == "clf" else "yield_t_ha"
        nat = a.groupby("crop")[col].mean() if kind == "clf" else a.groupby("crop")[col].median()
        oof.loc[b.index, "National prevalence (baseline)" if kind == "clf" else "National crop median (baseline)"] = b.crop.map(nat).values
        oof.loc[b.index, "Same-state prevalence (baseline)" if kind == "clf" else "Same-state median (baseline)"] = oof_state_prior(a, b, col, nat)
    for name, (make, featurize, space) in models.items():
        t0 = time.time()
        chosen, fit_s = [], []
        for fold, (tr, te) in enumerate(folds):
            a, b = data.iloc[tr], data.iloc[te]
            best, scores = inner_select(kind, make, featurize, space, a)
            chosen.append({"params": {k: (list(v) if isinstance(v, tuple) else v) for k, v in best.items()}, "inner_scores": scores})
            xa, xb = featurize(a, b)
            t1 = time.time()
            if kind == "clf":
                oof.loc[b.index, name] = make(best).fit(xa, a.established).predict_proba(xb)[:, 1]
            else:
                oof.loc[b.index, name] = np.exp(make(best).fit(xa, np.log(a.yield_t_ha)).predict(xb))
            fit_s.append(time.time() - t1)
        out[name] = {"chosen": chosen, "fit_seconds": float(np.mean(fit_s)), "total_seconds": time.time() - t0}
        print(f"  {kind} {name:<32} done in {time.time() - t0:.0f}s; picks {[c['params'] for c in chosen]}", flush=True)

    board = []
    for col in [c for c in oof.columns if c not in ("key", "state", "crop", "established", "share", "yield_t_ha")]:
        if kind == "clf":
            m = lambda d: {"roc_auc": float(roc_auc_score(d.established, d[col])),  # noqa: E731
                           "avg_precision": float(average_precision_score(d.established, d[col])), **ranking_metrics(d, col)}
        else:
            def m(d):
                e = ape(d.yield_t_ha.values, d[col].values)
                return {"median_ape": float(np.median(e)), "within_20pct": float((e <= 0.2).mean()),
                        "mae_t_ha": float(np.mean(np.abs(d[col] - d.yield_t_ha)))}
        board.append({"model": col, **m(oof), "punjab": m(oof[oof.state == "Punjab"]), **{k: v for k, v in out.get(col, {}).items() if k != "chosen"},
                      "chosen": out.get(col, {}).get("chosen")})
    return {"board": board}


def main():
    t0 = time.time()
    df = build_frame()
    res = {"data": {"rows": len(df), "districts": int(df.key.nunique()), "yield_rows": int(df.yield_t_ha.notna().sum()),
                    "punjab_districts": int(df[df.state == "Punjab"].key.nunique())},
           "protocol": "outer GroupKFold(5) by district; inner GroupKFold(3) on training districts for hyperparameters; "
                       "classification selected by average precision, regression by median absolute % error",
           "classification": run("clf", df, CLF), "regression": run("reg", df, REG), "seconds": None}
    res["seconds"] = round(time.time() - t0)
    (OUT / "model_comparison.json").write_text(json.dumps(res, indent=1))
    for r in res["classification"]["board"]:
        print(f"  {r['model']:<34} AUC {r['roc_auc']:.3f} AP {r['avg_precision']:.3f} P@3 {r['precision_at_3']:.3f}"
              f" | Punjab P@3 {r['punjab']['precision_at_3']:.3f}")
    for r in res["regression"]["board"]:
        print(f"  {r['model']:<34} medAPE {r['median_ape']:.3f} w20 {r['within_20pct']:.2f} MAE {r['mae_t_ha']:.2f}"
              f" | Punjab medAPE {r['punjab']['median_ape']:.3f}")
    print(f"total {res['seconds']}s")


if __name__ == "__main__":
    main()
