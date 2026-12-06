"""Hourly forecast lookups from Open-Meteo (free, no API key)."""
from datetime import datetime, timezone

import requests
from django.core.cache import cache

FORECAST = "https://api.open-meteo.com/v1/forecast"
TIMEOUT = 30
CHUNK = 40  # locations per request
FORECAST_DAYS = 16
MM_PER_INCH = 25.4
CM_PER_INCH = 2.54


def _key(lat, lon):
    return (round(lat, 2), round(lon, 2))


def fetch_hourly(points):
    """Hourly forecasts for many (lat, lon) points.

    Returns {key: {"times": [datetime UTC], "wind": mph[], "rain": in/hr[], "snow": in/hr[]}}
    keyed by rounded coordinates so nearby checkpoints share one lookup.
    """
    keys = sorted({_key(*p) for p in points})
    result, missing = {}, []
    for k in keys:
        hit = cache.get(f"wx:{k[0]}:{k[1]}")
        if hit:
            result[k] = hit
        else:
            missing.append(k)
    for i in range(0, len(missing), CHUNK):
        chunk = missing[i : i + CHUNK]
        params = {
            "latitude": ",".join(str(k[0]) for k in chunk),
            "longitude": ",".join(str(k[1]) for k in chunk),
            "hourly": "wind_speed_10m,rain,snowfall",
            "wind_speed_unit": "mph",
            "timezone": "UTC",
            "forecast_days": FORECAST_DAYS,
        }
        try:
            r = requests.get(FORECAST, params=params, timeout=TIMEOUT)
            r.raise_for_status()
            data = r.json()
        except (requests.RequestException, ValueError) as exc:
            raise RuntimeError(f"weather lookup failed: {exc}") from exc
        if isinstance(data, dict):
            data = [data]
        for k, loc in zip(chunk, data):
            h = loc["hourly"]
            entry = {
                "times": [datetime.fromisoformat(t).replace(tzinfo=timezone.utc) for t in h["time"]],
                "wind": [v or 0.0 for v in h["wind_speed_10m"]],
                "rain": [(v or 0.0) / MM_PER_INCH for v in h["rain"]],
                "snow": [(v or 0.0) / CM_PER_INCH for v in h["snowfall"]],
            }
            cache.set(f"wx:{k[0]}:{k[1]}", entry, 15 * 60)
            result[k] = entry
    return result


def conditions_at(forecast, point, when):
    """Weather at `point` for the hour containing `when` (aware datetime).

    Returns (wind_mph, rain_in_hr, snow_in_hr, beyond_forecast_bool).
    """
    entry = forecast[_key(*point)]
    times = entry["times"]
    idx = int((when - times[0]).total_seconds() // 3600)
    beyond = idx >= len(times) or idx < 0
    idx = min(max(idx, 0), len(times) - 1)
    return entry["wind"][idx], entry["rain"][idx], entry["snow"][idx], beyond
