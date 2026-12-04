"""Alternatives to wheat/paddy: climate twins, FAO GAEZ lookup, price statistics — real data files, no network."""
import pytest

from services import alternatives as A
from test_model import CLIM, SOIL

pytestmark = pytest.mark.skipif(not A.VEC or not A.MIX, reason="twin data not built")


def test_twins_are_outside_punjab_and_ranked():
    tw = A.twins(CLIM, SOIL, 0.97)
    assert len(tw["twins"]) == 8
    assert all(t["state"] != "Punjab" for t in tw["twins"])
    sims = [t["similarity"] for t in tw["twins"]]
    assert sims == sorted(sims, reverse=True)


def test_twin_support_counts_real_districts():
    tw = A.twins(CLIM, SOIL, 0.97)
    wheat = A.twin_support(tw, "Wheat")
    assert wheat["of"] == 8 and 0 <= wheat["n"] <= 8


@pytest.mark.skipif(not A.GAEZ, reason="GAEZ extract not built")
def test_gaez_point_inside_punjab():
    g = A.gaez_point(30.80, 75.70)
    assert g["whe"]["suitable"] and 2 < g["whe"]["t_ha_dw"] < 10
    assert A.gaez_point(10.0, 10.0) == {}


def test_price_stats_from_history(monkeypatch):
    monkeypatch.setattr(A, "official", lambda: {})
    monkeypatch.setattr(A, "prices", lambda: {"Potato": {"yearly_median": {"2020": 900, "2021": 700, "2022": 1100,
                                                                         "2023": 1000, "2024": 1300, "2025": 1200},
                                                         "state": "Punjab", "markets": 40, "sampled": 900, "archive_records": 1}})
    ps = A.price_stats("Potato")
    assert ps["typical"] == 1200 and ps["low"] == 700 and ps["high"] == 1300
    assert A.price_stats("Nothing") is None


def test_official_monthly_prices_take_precedence(monkeypatch):
    monthly = {f"{y}-{m:02d}": float(p) for y, p in ((2024, 1000), (2025, 600), (2026, 800)) for m in range(1, 13)}
    monkeypatch.setattr(A, "official", lambda: {"Potato": {"monthly": monthly, "state": "Punjab", "portal_name": "Potato",
                                                           "source": "Agmarknet 2.0"}})
    ps = A.price_stats("Potato")
    assert ps["official"] and ps["typical"] == 800 and ps["low"] == 600 and ps["high"] == 1000
