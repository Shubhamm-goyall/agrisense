"""Planner maths: FAO-56 water budget, economics, calendar — pure functions, no network."""
import datetime as dt

import numpy as np
import pytest

from services import planner as P

# A Ludhiana-like climatology (monthly ET0 and rain, mm)
ET0 = [45, 65, 110, 160, 200, 195, 150, 135, 120, 100, 65, 45]
RAIN = [30, 35, 25, 12, 20, 70, 220, 200, 110, 15, 5, 15]


def test_kc_curve_length_matches_stages():
    for crop, c in P.CROPS.items():
        assert len(P.kc_curve(crop)) == sum(c["stages"]), crop


def test_effective_rain_is_capped_and_monotonic():
    assert P.effective_rain(0) == 0
    assert P.effective_rain(100) < 100
    assert P.effective_rain(300) > P.effective_rain(200)


def test_paddy_needs_far_more_water_than_wheat():
    rice = P.water_need("rice", ET0, RAIN)
    wheat = P.water_need("wheat", ET0, RAIN)
    assert rice["irrigation_mm"] > 2 * wheat["irrigation_mm"]
    assert rice["etc_mm"] > wheat["etc_mm"]


def test_wheat_gets_pau_stage_irrigations():
    w = P.water_need("wheat", ET0, RAIN)
    assert 22 in w["irrigation_days"] and 52 in w["irrigation_days"]
    assert 3 <= w["irrigations"] <= 7


def test_economics_profit_is_gross_minus_cost():
    e = P.economics("wheat", 5.0, 4.0, 6.0)
    assert e["profit_acre"] == pytest.approx(e["gross_acre"] - e["cost_acre"], abs=2)
    assert e["profit_lo_acre"] < e["profit_acre"] < e["profit_hi_acre"]
    assert P.economics("guar", 1.0, 0.8, 1.2) is None  # no MSP


def test_cost_per_quintal_matches_official_margin():
    # Cabinet 2027-28: wheat MSP 2610 at 106% over cost -> ~1267/q (stated 1264)
    assert abs(P.CROPS["wheat"]["cost_per_q"] - 1264) < 10


def test_season_start_is_never_in_the_past():
    today = dt.date(2026, 12, 3)
    for crop in P.CROPS:
        assert P.season_start(crop, today=today) >= today


def test_calendar_is_sorted_and_ends_with_harvest():
    w = P.water_need("wheat", ET0, RAIN)
    cal = P.calendar("wheat", w)
    days = [e["day"] for e in cal["events"]]
    assert days == sorted(days)
    assert cal["events"][0]["type"] in ("sow", "fertilizer")
    assert cal["events"][-1]["type"] == "harvest"
    assert cal["fert_ref"].startswith("PAU")


def test_minmax_handles_missing_and_ties():
    assert P._minmax([None, None]) == [0.5, 0.5] or P._minmax([None, None]) == [0.0, 0.0]
    assert P._minmax([3, 3]) == [0.5, 0.5]
    assert P._minmax([1, 2], invert=True) == [1.0, 0.0]


def test_objective_weights_sum_to_one():
    for name, w in P.OBJECTIVES.items():
        assert sum(w.values()) == pytest.approx(1.0), name


# ---------------------------------------------------------------- seasonal forecast + water saving
def _fake_outlook(months, temp=1.0, rain=10.0):
    return {"model": "test", "months": [{"year": y, "month": m, "days": 30, "temp": 20, "temp_anom": temp,
                                          "rain_anom": rain, "solar_anom": 0.0} for y, m in months]}


def test_forecast_only_touches_months_the_crop_is_in_the_field():
    import train_district as TD
    from test_model import CLIM
    win = P.window_months("wheat")
    inside, outside = win[1], (win[-1][0] + 1, win[-1][1])
    adj, hits = P.outlook_climate(CLIM, _fake_outlook([inside, outside]), "wheat")
    assert [(h["year"], h["month"]) for h in hits] == [inside]
    k_in = TD.MONTHS[inside[1] - 1]
    assert adj["T2M"][k_in] == CLIM["T2M"][k_in] + 1.0
    untouched = [m for m in TD.MONTHS if m != k_in]
    assert all(adj["T2M"][m] == CLIM["T2M"][m] for m in untouched)


def test_no_forecast_overlap_means_normals():
    from test_model import CLIM
    adj, hits = P.outlook_climate(CLIM, _fake_outlook([(1990, 1)]), "rice")
    assert adj is None and hits == []


def test_water_saving_never_invents_numbers():
    rows = P.water_saving("rice", 900, sand=30)
    ids = [r["id"] for r in rows]
    assert {"dsr", "no_ponding", "laser"} <= set(ids)
    for r in rows:
        assert (r["pct"] is None) == (r["m3_acre"] is None)
        assert r["ref"]
    # PAU: DSR only on medium-to-heavy soils
    assert not next(r for r in P.water_saving("rice", 900, sand=80) if r["id"] == "dsr")["suitable"]


def test_sowing_windows_are_date_aware():
    late = P.sow_plan("wheat", dt.date(2026, 12, 4))
    assert late["status"] == "late" and "PBW 771" in late["varieties"] and late["penalty_q_acre"] > 3
    assert P.sow_plan("wheat", dt.date(2026, 11, 5))["status"] == "open"
    assert P.sow_plan("mustard", dt.date(2026, 12, 4))["status"] == "missed"
    assert P.sow_plan("moong", dt.date(2027, 3, 25), "Zaid")["window_id"] == "summer"
    up = P.sow_plan("rice", dt.date(2026, 12, 4))
    assert up["status"] == "upcoming" and up["date"] == dt.date(2027, 6, 20)


# ---------------------------------------------------------------- weather -> yield (seasonal forecast) model
def test_forecast_effect_needs_forecast_months():
    from test_model import CLIM
    assert P.forecast_effect("wheat", CLIM, [], 0.97) is None


def test_forecast_effect_respects_calibration():
    from test_model import CLIM
    if P.FC is None:
        pytest.skip("forecast model not trained")
    win = P.window_months("wheat")
    hits = [{"year": y, "month": m, "days": 30, "temp_anom": 2.0, "rain_anom": -20.0, "solar_anom": 0.0} for y, m in win[-3:]]
    india = P.forecast_effect("wheat", CLIM, hits, 0.97)
    assert india is not None and -0.5 < india["pct"] < 0.5
    assert abs(np.log1p(india["pct"]) - np.log1p(india["raw_pct"]) * india["calibration"]) < 1e-9
    punjab = P.forecast_effect("wheat", CLIM, hits, 0.97, punjab=True)
    assert punjab["calibration"] == P.FC["calibration"]["punjab"].get("wheat", india["calibration"])


def test_expected_extremes_delta_method():
    import train_forecast as TF
    q = {str(m): {"tx": list(np.linspace(20, 42, 21)), "tn": list(np.linspace(-2, 20, 21))} for m in range(1, 13)}
    warm = TF.expected_extremes(q, 4, 3.0, 30)
    assert warm["hot35"] > 0 and warm["hot40"] > 0 and warm["frost"] < 0
    assert all(abs(v) < 1e-9 for v in TF.expected_extremes(q, 4, 0.0, 30).values())
