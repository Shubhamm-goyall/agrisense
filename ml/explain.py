"""
Model-agnostic SHAP for the district model.

shap.TreeExplainer does not handle scikit-learn HistGradientBoosting categorical splits correctly
(its values failed the additivity check by ~2.8 log-odds on average), so AgriSense uses the
permutation explainer on the model's log-odds with a 100-row background sample. It is additive by
construction: base value + sum(SHAP) == model log-odds for every row.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def logit_fn(model, features):
    def f(X):
        p = model.predict_proba(pd.DataFrame(X, columns=features))[:, 1]
        p = np.clip(p, 1e-6, 1 - 1e-6)
        return np.log(p / (1 - p))
    return f


def explainer(model, background: pd.DataFrame, features: list[str]):
    import shap
    masker = shap.maskers.Independent(background[features], max_samples=len(background))
    return shap.PermutationExplainer(logit_fn(model, features), masker)


def shap_values(model, background, features, X: pd.DataFrame, max_evals: int = 200):
    ex = explainer(model, background, features)
    res = ex(X[features], max_evals=max(max_evals, 2 * len(features) + 1), silent=True)
    return res.values, np.asarray(res.base_values)
