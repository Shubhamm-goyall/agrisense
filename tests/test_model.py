"""Model artefacts and feature definitions: train/serve consistency and sanity of saved metrics."""
import json

import numpy as np
import pandas as pd

import train_district as TD
from explain import logit_fn, shap_values
from services import planner as P

CLIM = {k: {m: v for m, v in zip(TD.MONTHS + ["ANN"], vals)} for k, vals in {
    "T2M": [12, 15, 21, 27, 32, 33, 31, 30, 29, 25, 19, 14, 24],
    "T2M_MAX": [25, 28, 34, 41, 45, 46, 41, 38, 37, 35, 30, 26, 46],
    "T2M_MIN": [0, 2, 7, 12, 17, 21, 23, 23, 19, 12, 5, 1, 0],
    "PRECTOTCORR": [1, 1.2, 0.8, 0.4, 0.7, 2.3, 7, 6.5, 3.7, 0.5, 0.2, 0.5, 2],
    "RH2M": [70, 62, 50, 35, 30, 45, 72, 78, 70, 55, 60, 70, 58],
    "ALLSKY_SFC_SW_DWN": [3.5, 4.5, 5.5, 6.5, 7, 6.5, 5.5, 5.2, 5.4, 5, 4, 3.4, 5.2],
}.items()}
SOIL = {"phh2o": 7.8, "soc": 9.9, "nitrogen": 0.8, "clay": 27, "sand": 38, "silt": 35, "cec": 15.8, "bdod": 1.5}


def test_crop_windows_cover_growing_duration():
    for crop in TD.CROP_IDS:
        w = TD.WINDOWS[crop]
        assert len(w) >= 2 and w[0] == TD.KNOW[crop]["sow_month"] - 1


def test_climate_features_are_finite():
    for crop in TD.CROP_IDS:
        f = TD.climate_features(CLIM, crop)
        assert set(f) == set(TD.FEATURES_CLIMATE)
        assert all(np.isfinite(v) for v in f.values())


def test_served_model_scores_all_crops_in_range():
    df = P.score(CLIM, SOIL, "assured", "Punjab")
    assert len(df) == len(TD.CROP_IDS)
    for col in ("p_land", "p_local"):
        assert df[col].between(0, 1).all()
    assert (df.yield_lo <= df.yield_t_ha).all() and (df.yield_t_ha <= df.yield_hi).all()


def test_punjab_rabi_prefers_wheat():
    df = P.score(CLIM, SOIL, "assured", "Punjab").set_index("crop")
    rabi = df.loc[P.SEASON_CROPS["Rabi"]]
    assert rabi.p_local.idxmax() == "wheat"


def test_shap_is_additive():
    b = P.BUNDLE
    X = pd.DataFrame(P._rows(CLIM, SOIL, "assured", "Punjab"))[TD.FEATURES].head(4)
    sv, base = shap_values(b["clf_agro"], b["background"], TD.FEATURES, X, max_evals=60)
    out = logit_fn(b["clf_agro"], TD.FEATURES)(X.values)
    assert np.allclose(base + sv.sum(1), out, atol=1e-6)


def test_saved_metrics_beat_national_baseline():
    m = json.loads((TD.OUT / "district_metrics.json").read_text())
    board = {r["id"]: r for r in m["classification"]}
    served = board[m["selected"]["clf"]]
    assert served["roc_auc"] > board["national"]["roc_auc"]
    assert served["precision_at_3"] > board["national"]["precision_at_3"]
