"""Live weather and multi-year climate normals from Open-Meteo (ERA5 reanalysis)."""
from __future__ import annotations

import datetime as dt
from collections import defaultdict

import httpx

from .cache import cached

SEASONS = {
    "Kharif": {"months": [6, 7, 8, 9, 10], "label": "Kharif · Jun–Oct", "sow": "June – July"},
    "Rabi":   {"months": [11, 12, 1, 2, 3], "label": "Rabi · Nov–Mar",  "sow": "October – December"},
    "Zaid":   {"months": [3, 4, 5, 6],      "label": "Zaid · Mar–Jun",  "sow": "March – April"},
}

WMO = {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Fog",
       51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 61: "Light rain", 63: "Rain",
       65: "Heavy rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow", 80: "Showers",
       81: "Showers", 82: "Violent showers", 95: "Thunderstorm", 96: "Thunderstorm", 99: "Thunderstorm"}


def current_season(today: dt.date | None = None) -> str:
    m = (today or dt.date.today()).month
    if m in (6, 7, 8, 9):
        return "Kharif"
    if m in (10, 11, 12, 1, 2):
        return "Rabi"
    return "Zaid"


@cached(ttl=1800, persist="forecast_7d")
def forecast(lat: float, lon: float) -> dict:
    r = httpx.get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 7,
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code,precipitation",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,"
                 "precipitation_probability_max,weather_code",
    }, timeout=15)
    d = r.json()
    cur = d.get("current", {})
    daily = d.get("daily", {})
    days = [{
        "date": daily["time"][i],
        "tmax": daily["temperature_2m_max"][i],
        "tmin": daily["temperature_2m_min"][i],
        "rain": daily["precipitation_sum"][i],
        "rain_prob": (daily.get("precipitation_probability_max") or [None] * 7)[i],
        "code": daily["weather_code"][i],
        "text": WMO.get(daily["weather_code"][i], "—"),
    } for i in range(len(daily.get("time", [])))]
    return {
        "now": {"temp": cur.get("temperature_2m"), "humidity": cur.get("relative_humidity_2m"),
                "wind": cur.get("wind_speed_10m"), "rain": cur.get("precipitation"),
                "code": cur.get("weather_code"), "text": WMO.get(cur.get("weather_code"), "—")},
        "days": days,
        "elevation": d.get("elevation"),
    }


@cached(ttl=86400 * 30, persist="climate_normals")
def climate_normals(lat: float, lon: float, years: int = 5) -> dict:
    """Monthly normals over the last `years` complete years of ERA5 reanalysis."""
    end_year = dt.date.today().year - 1
    start = dt.date(end_year - years + 1, 1, 1)
    end = dt.date(end_year, 12, 31)
    r = httpx.get("https://archive-api.open-meteo.com/v1/archive", params={
        "latitude": lat, "longitude": lon, "start_date": start.isoformat(),
        "end_date": end.isoformat(), "timezone": "auto",
        "daily": "temperature_2m_mean,relative_humidity_2m_mean,precipitation_sum,et0_fao_evapotranspiration",
    }, timeout=40)
    daily = r.json()["daily"]
    temp, hum = defaultdict(list), defaultdict(list)
    rain, et0 = defaultdict(float), defaultdict(float)
    for t, tm, rh, pr, ev in zip(daily["time"], daily["temperature_2m_mean"], daily["relative_humidity_2m_mean"],
                                 daily["precipitation_sum"], daily["et0_fao_evapotranspiration"]):
        m = int(t[5:7])
        if tm is not None:
            temp[m].append(tm)
        if rh is not None:
            hum[m].append(rh)
        rain[m] += pr or 0.0
        et0[m] += ev or 0.0
    months = [{
        "month": m,
        "temp": sum(temp[m]) / len(temp[m]) if temp[m] else None,
        "humidity": sum(hum[m]) / len(hum[m]) if hum[m] else None,
        "rain": rain[m] / years,
        "et0": et0[m] / years,
    } for m in range(1, 13)]
    return {"months": months, "years": f"{start.year}–{end.year}",
            "annual_rain": sum(m["rain"] for m in months), "annual_et0": sum(m["et0"] for m in months)}


def season_features(normals: dict, season: str) -> dict:
    """Model inputs for one growing season: mean temp & RH, mean monthly rainfall."""
    ms = [normals["months"][m - 1] for m in SEASONS[season]["months"]]
    return {
        "temperature": sum(m["temp"] for m in ms) / len(ms),
        "humidity": sum(m["humidity"] for m in ms) / len(ms),
        "rainfall": sum(m["rain"] for m in ms) / len(ms),
    }


@cached(ttl=6 * 3600, persist="seasonal_outlook")
def seasonal_outlook(lat: float, lon: float) -> dict:
    """Next ~6 months from the ECMWF SEAS5 seasonal forecast (51-member ensemble mean, via Open-Meteo).

    Anomalies are relative to the forecast system's own hindcast climate, so they can be added to any
    long-term normal (the "delta method") without inheriting the seasonal model's local biases."""
    r = httpx.get("https://seasonal-api.open-meteo.com/v1/seasonal", params={
        "latitude": lat, "longitude": lon, "models": "ecmwf_seas5",
        "monthly": "temperature_2m_mean,temperature_2m_anomaly,precipitation_mean,precipitation_anomaly,"
                   "shortwave_radiation_anomaly"}, timeout=30)
    r.raise_for_status()
    m = r.json()["monthly"]
    months = []
    for i, t in enumerate(m["time"]):
        y, mo = int(t[:4]), int(t[5:7])
        days = (dt.date(y + mo // 12, mo % 12 + 1, 1) - dt.date(y, mo, 1)).days
        ta, pa, sa = m["temperature_2m_anomaly"][i], m["precipitation_anomaly"][i], m["shortwave_radiation_anomaly"][i]
        if ta is None or pa is None:
            continue
        months.append({"year": y, "month": mo, "days": days, "temp": m["temperature_2m_mean"][i], "temp_anom": round(ta, 2),
                       "rain_anom": round(pa, 1), "solar_anom": round((sa or 0) / days, 3)})  # MJ/m²/month -> MJ/m²/day (POWER's unit)
    return {"model": "ECMWF SEAS5 seasonal forecast · 51-member ensemble mean (Open-Meteo)", "months": months,
            "issued": f"{months[0]['year']}-{months[0]['month']:02d}" if months else None}
