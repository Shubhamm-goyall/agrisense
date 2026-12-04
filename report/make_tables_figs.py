"""Builds chapters/gen_ml.tex and the result charts in figures/ from the saved experiment files.
Run: .venv/bin/python agrisense/report/make_tables_figs.py"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

R = Path(__file__).resolve().parent
A = R.parent / "ml" / "artifacts"
F = R / "figures"
cmp_ = json.loads((A / "model_comparison.json").read_text())
dm = json.loads((A / "district_metrics.json").read_text())
ex = json.loads((A / "district_experiments.json").read_text())
fc = json.loads((A / "forecast_metrics.json").read_text())

plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"], "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 220, "savefig.bbox": "tight"})
GREEN, GREY, BLUE, AMBER = "#3d7a2a", "#9a9a9a", "#2f6db5", "#c98a1a"


def f3(x):
    return f"{x:.3f}"


def fmt_params(p):
    out = []
    for k, v in p.items():
        if k == "h":
            v = "(" + ", ".join(str(i) for i in v) + ")"
        elif k == "depth" and v is None:
            v = "none"
        name = {"lr": "learning rate", "leaves": "max leaves", "l2": "L2", "k": "k", "C": "C", "alpha": "alpha",
                "h": "hidden layers", "depth": "max depth", "leaf": "min leaf"}[k]
        out.append(f"{name} {v}")
    return ", ".join(out)


SPACE = {
    "Logistic regression": "C $\\in$ \\{0.05, 0.5, 5\\}",
    "k-nearest neighbours": "k $\\in$ \\{15, 31, 61\\}, distance weighting",
    "Multilayer perceptron": "hidden layers $\\in$ \\{(64), (128, 64)\\}, alpha $\\in$ \\{10$^{-4}$, 10$^{-2}$\\}, early stopping",
    "Random forest": "300 trees, max depth $\\in$ \\{12, none\\}, min samples per leaf $\\in$ \\{1, 5\\}",
    "Gradient boosting (histogram)": "400 iterations, learning rate $\\in$ \\{0.03, 0.05, 0.1\\}, max leaves $\\in$ \\{15, 31, 63\\}, L2 $\\in$ \\{0, 1\\}",
}
SPACE_REG = {
    "Ridge regression": "alpha $\\in$ \\{0.1, 1, 10\\}",
    "k-nearest neighbours": "k $\\in$ \\{5, 15, 31\\}, distance weighting",
    "Random forest": "300 trees, max depth $\\in$ \\{12, none\\}, min samples per leaf $\\in$ \\{1, 5\\}",
    "Gradient boosting (histogram)": "400 iterations, learning rate $\\in$ \\{0.03, 0.05, 0.1\\}, max leaves $\\in$ \\{15, 31, 63\\}, L2 $\\in$ \\{0, 1\\}",
}
cb, rb = cmp_["classification"]["board"], cmp_["regression"]["board"]
served = next(r for r in dm["classification"] if r["id"] == "model_state")
served_y = next(r for r in dm["yield"] if r["id"] == "y_model_state")

L = []
w = L.append
# ---- search space
w("\\begin{tbl}\n\\tcap{tab:hpspace}{Hyperparameter search space (inner grouped cross-validation, 3 folds)}")
w("\\noindent\\begin{tabularx}{\\textwidth}{|>{\\raggedright\\arraybackslash}p{1.25in}|>{\\raggedright\\arraybackslash}p{0.75in}|X|}\n\\hline")
w("\\B{Model family} & \\B{Task} & \\B{Values searched}\\\\ \\hline")
for m, s in SPACE.items():
    w(f"{m} & Suitability & {s}\\\\ \\hline")
for m, s in SPACE_REG.items():
    w(f"{m} & Yield & {s}\\\\ \\hline")
w("\\end{tabularx}\n\\end{tbl}\n")

# ---- chosen per fold
w("\\begin{tbl}\n\\tcap{tab:hpchosen}{Hyperparameters chosen on the training districts of each outer fold}")
w("\\noindent\\begin{tabularx}{\\textwidth}{|>{\\raggedright\\arraybackslash}p{1.35in}|>{\\raggedright\\arraybackslash}p{0.7in}|X|}\n\\hline")
w("\\B{Model} & \\B{Task} & \\B{Setting chosen (outer folds 1 to 5)}\\\\ \\hline")
for task, board in (("Suitability", cb), ("Yield", rb)):
    for r in board:
        if not r.get("chosen"):
            continue
        ps = [fmt_params(c["params"]) for c in r["chosen"]]
        uniq = []
        for i, p in enumerate(ps, 1):
            if uniq and uniq[-1][1] == p:
                uniq[-1][0].append(i)
            else:
                uniq.append([[i], p])
        txt = "; ".join((f"folds {g[0][0]} and {g[0][-1]}: " if len(g[0]) == 2 else f"folds {g[0][0]} to {g[0][-1]}: " if len(g[0]) > 2 else f"fold {g[0][0]}: ") + g[1] for g in uniq)
        if len(set(ps)) == 1:
            txt = f"all folds: {ps[0]}"
        w(f"{r['model']} & {task} & {txt}\\\\ \\hline")
w("\\end{tabularx}\n\\end{tbl}\n")

# ---- HGB grid (mean inner AP over outer folds)
hgb = next(r for r in cb if r["model"].startswith("Gradient"))
grid = {}
for c in hgb["chosen"]:
    for s in c["inner_scores"]:
        key = (s["params"]["lr"], s["params"]["leaves"], s["params"]["l2"])
        grid.setdefault(key, []).append(s["inner"])
mean_grid = {k: float(np.mean(v)) for k, v in grid.items()}
best_key = max(mean_grid, key=mean_grid.get)
w("\\begin{tbl}\n\\tcap{tab:hpgrid}{Gradient boosting grid: inner average precision, mean over the five outer folds}")
w("\\noindent\\begin{tabularx}{\\textwidth}{|c|c|X|X|}\n\\hline")
w("\\B{Learning rate} & \\B{Max leaves} & \\B{AP with L2 = 0} & \\B{AP with L2 = 1}\\\\ \\hline")
for lr in (0.03, 0.05, 0.1):
    for lv in (15, 31, 63):
        cells = []
        for l2 in (0.0, 1.0):
            v = f3(mean_grid[(lr, lv, l2)])
            cells.append(f"\\B{{{v}}}" if (lr, lv, l2) == best_key else v)
        w(f"{lr} & {lv} & {cells[0]} & {cells[1]}\\\\ \\hline")
w("\\end{tabularx}\n\\end{tbl}\n")

# ---- classification comparison
w("\\begin{tbl}\n\\tcap{tab:clfcompare}{Suitability models on unseen districts (outer grouped cross-validation, 664 districts, 13,280 rows)}")
w("\\noindent\\begin{tabularx}{\\textwidth}{|>{\\raggedright\\arraybackslash}X|c|c|c|c|c|}\n\\hline")
w("\\B{Model} & \\B{ROC AUC} & \\B{AP} & \\B{P@3} & \\B{Top-1} & \\B{Punjab P@3}\\\\ \\hline")
best_ap = max(r["avg_precision"] for r in cb)
for r in cb:
    ap = f3(r["avg_precision"])
    ap = f"\\B{{{ap}}}" if abs(r["avg_precision"] - best_ap) < 5e-4 else ap
    w(f"{r['model']} & {f3(r['roc_auc'])} & {ap} & {f3(r['precision_at_3'])} & {f3(r['top1_is_main_crop'])} & {f3(r['punjab']['precision_at_3'])}\\\\ \\hline")
w(f"Served model: gradient boosting with state prior & {f3(served['roc_auc'])} & {f3(served['avg_precision'])} & {f3(served['precision_at_3'])} & {f3(served['top1_is_main_crop'])} & {f3(served['punjab']['precision_at_3'])}\\\\ \\hline")
w("\\end{tabularx}\n\\end{tbl}\n")

# ---- yield comparison
w("\\begin{tbl}\n\\tcap{tab:regcompare}{Yield models on unseen districts (5,830 district and crop rows where the crop is grown)}")
w("\\noindent\\begin{tabularx}{\\textwidth}{|>{\\raggedright\\arraybackslash}X|c|c|c|c|}\n\\hline")
w("\\B{Model} & \\B{Median error} & \\B{Within 20\\%} & \\B{MAE (t/ha)} & \\B{Punjab median error}\\\\ \\hline")
for r in rb:
    w(f"{r['model']} & {r['median_ape']*100:.1f}\\% & {r['within_20pct']*100:.0f}\\% & {r['mae_t_ha']:.2f} & {r['punjab']['median_ape']*100:.1f}\\%\\\\ \\hline")
w(f"Served model: gradient boosting with state prior & {served_y['mape']*100:.1f}\\% & {served_y['within_20pct']*100:.0f}\\% & n/a & {served_y['punjab']['mape']*100:.1f}\\%\\\\ \\hline")
w("\\end{tabularx}\n\\end{tbl}\n")
(R / "chapters" / "gen_ml.tex").write_text("\n".join(L))

# ------------------------------------------------------------------ charts
short = {"National prevalence (baseline)": "National\nbaseline", "Same-state prevalence (baseline)": "State\nbaseline",
         "Logistic regression": "Logistic\nregression", "k-nearest neighbours": "kNN", "Multilayer perceptron": "MLP",
         "Random forest": "Random\nforest", "Gradient boosting (histogram)": "Gradient\nboosting"}
fig, ax = plt.subplots(figsize=(7.2, 3.2))
x = np.arange(len(cb))
ax.bar(x - 0.2, [r["avg_precision"] for r in cb], 0.38, label="Average precision", color=GREEN)
ax.bar(x + 0.2, [r["precision_at_3"] for r in cb], 0.38, label="Precision at 3", color=BLUE)
for i, r in enumerate(cb):
    ax.text(i - 0.2, r["avg_precision"] + 0.01, f"{r['avg_precision']:.2f}", ha="center", fontsize=7.5)
    ax.text(i + 0.2, r["precision_at_3"] + 0.01, f"{r['precision_at_3']:.2f}", ha="center", fontsize=7.5)
ax.set_xticks(x, [short[r["model"]] for r in cb], fontsize=8.5)
ax.set_ylim(0.5, 1.0); ax.set_ylabel("Score on unseen districts"); ax.legend(frameon=False, ncol=2, loc="upper left")
fig.savefig(F / "chart_model_comparison.png"); plt.close(fig)

rshort = {"National crop median (baseline)": "National\nmedian", "Same-state median (baseline)": "State\nmedian",
          "Ridge regression": "Ridge", "k-nearest neighbours": "kNN", "Random forest": "Random\nforest",
          "Gradient boosting (histogram)": "Gradient\nboosting"}
fig, ax = plt.subplots(figsize=(7.2, 3.0))
x = np.arange(len(rb))
ax.bar(x - 0.2, [r["median_ape"] * 100 for r in rb], 0.38, label="All India", color=AMBER)
ax.bar(x + 0.2, [r["punjab"]["median_ape"] * 100 for r in rb], 0.38, label="Punjab districts", color=GREEN)
for i, r in enumerate(rb):
    ax.text(i - 0.2, r["median_ape"] * 100 + 0.5, f"{r['median_ape']*100:.1f}", ha="center", fontsize=7.5)
    ax.text(i + 0.2, r["punjab"]["median_ape"] * 100 + 0.5, f"{r['punjab']['median_ape']*100:.1f}", ha="center", fontsize=7.5)
ax.set_xticks(x, [rshort[r["model"]] for r in rb], fontsize=8.5)
ax.set_ylabel("Median absolute error (%)"); ax.legend(frameon=False)
fig.savefig(F / "chart_yield_comparison.png"); plt.close(fig)

ab = ex["ablation"]
fig, ax = plt.subplots(figsize=(6.6, 2.8))
names = [a["group"] for a in ab]
ax.barh(names, [a["avg_precision"] for a in ab], color=[GREY if a["n_features"] < 12 else GREEN for a in ab])
for i, a in enumerate(ab):
    ax.text(a["avg_precision"] + 0.004, i, f"{a['avg_precision']:.3f} ({a['n_features']} features)", va="center", fontsize=8)
ax.set_xlim(0.55, 0.97); ax.set_xlabel("Average precision on unseen districts"); ax.invert_yaxis()
fig.savefig(F / "chart_ablation.png"); plt.close(fig)

cal = ex["calibration"]["reliability"]
fig, ax = plt.subplots(figsize=(3.6, 3.4))
ax.plot([0, 1], [0, 1], "--", color=GREY, lw=1, label="Perfect calibration")
ax.plot([c["predicted"] for c in cal], [c["observed"] for c in cal], "o-", color=GREEN, label="Served model")
ax.set_xlabel("Predicted probability"); ax.set_ylabel("Observed share established"); ax.legend(frameon=False, fontsize=8)
ax.set_title(f"ECE {ex['calibration']['ece']:.3f}, Brier {ex['calibration']['brier']:.3f}", fontsize=9)
fig.savefig(F / "chart_calibration.png"); plt.close(fig)

sh = ex["shap_global"]["features"][:12]
label = {"crop_code": "crop", "ann_rain": "annual rain", "cec": "soil CEC", "win_rh": "humidity in season",
         "win_solar": "sunshine in season", "win_temp": "mean temp in season", "coldest": "coldest month",
         "hottest": "hottest month", "monsoon_share": "monsoon share of rain", "win_tmax": "max temp in season",
         "irrigation": "irrigated share", "win_rain": "rain in season", "phh2o": "soil pH", "clay": "clay", "sand": "sand",
         "soc": "organic carbon", "ann_temp": "annual temp", "win_tmin": "min temp in season", "nitrogen": "soil nitrogen",
         "silt": "silt", "bdod": "bulk density", "win_months": "months in field"}
fig, ax = plt.subplots(figsize=(6.0, 3.3))
ax.barh([label.get(s["feature"], s["feature"]) for s in sh], [s["mean_abs_shap"] for s in sh], color=GREEN)
ax.invert_yaxis(); ax.set_xlabel("Mean absolute SHAP value (log odds)")
fig.savefig(F / "chart_shap.png"); plt.close(fig)

pc = dm["per_crop_auc"]
items = sorted(pc.items(), key=lambda kv: -kv[1])
fig, ax = plt.subplots(figsize=(7.2, 2.7))
ax.bar([k for k, _ in items], [v for _, v in items], color=GREEN)
ax.set_ylim(0.7, 1.0); ax.set_ylabel("ROC AUC"); plt.xticks(rotation=60, fontsize=8)
fig.savefig(F / "chart_per_crop_auc.png"); plt.close(fig)

schemes = [("Time forward\n(train to 2015,\ntest 2016 to 2022)", fc["time_forward"]), ("Leave years out", fc["leave_years_out"]),
           ("Leave districts out", fc["leave_districts_out"])]
fig, ax = plt.subplots(figsize=(6.4, 2.9))
x = np.arange(len(schemes))
allv = [s[1]["model"]["skill_vs_normal_year"] * 100 for s in schemes]
pb = [s[1].get("punjab", {}).get("skill_vs_normal_year", np.nan) * 100 if s[1].get("punjab") else np.nan for s in schemes]
ax.bar(x - 0.2, allv, 0.38, color=BLUE, label="All districts")
ax.bar(x + 0.2, pb, 0.38, color=GREEN, label="Punjab districts")
for i in range(len(schemes)):
    ax.text(i - 0.2, allv[i] + (0.4 if allv[i] >= 0 else -1.2), f"{allv[i]:.1f}", ha="center", fontsize=8)
    if not np.isnan(pb[i]):
        ax.text(i + 0.2, pb[i] + (0.4 if pb[i] >= 0 else -1.2), f"{pb[i]:.1f}", ha="center", fontsize=8)
ax.axhline(0, color="black", lw=0.8)
ax.set_xticks(x, [s[0] for s in schemes], fontsize=8); ax.set_ylabel("RMSE skill over normal year (%)"); ax.legend(frameon=False, fontsize=8)
fig.savefig(F / "chart_forecast_skill.png"); plt.close(fig)

lat = [("Field analysis\n(data cached)", 5.2), ("Text question\n(Gemini)", 9.8), ("Photo question\n(Gemini)", 17.1),
       ("Spoken answer starts\n(ElevenLabs, Hindi)", 0.46)]
fig, ax = plt.subplots(figsize=(6.4, 2.6))
ax.barh([l for l, _ in lat], [v for _, v in lat], color=[GREEN, BLUE, BLUE, AMBER])
for i, (_, v) in enumerate(lat):
    ax.text(v + 0.2, i, f"{v:g} s", va="center", fontsize=8.5)
ax.invert_yaxis(); ax.set_xlabel("Seconds (measured on the development laptop)")
fig.savefig(F / "chart_latency.png"); plt.close(fig)
print("ok; best HGB cell", best_key, round(mean_grid[best_key], 4))
