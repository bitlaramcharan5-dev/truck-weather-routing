"""Hourly forecast lookups from Open-Meteo (free, no API key)."""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests
from django.core.cache import cache

FORECAST = "https://api.open-meteo.com/v1/forecast"
TIMEOUT = 30
CHUNK = 25  # locations per request
FORECAST_DAYS = 7
RETRIES = 2
METNO = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
UA = "truck-weather-routing/1.0 (bitlaramcharan5@gmail.com)"
MS_TO_MPH = 2.23694
MM_PER_INCH = 25.4
CM_PER_INCH = 2.54


def _key(lat, lon):
    return (round(lat, 2), round(lon, 2))


def _metno_one(k):
    r = requests.get(METNO, params={"lat": k[0], "lon": k[1]}, headers={"User-Agent": UA}, timeout=TIMEOUT)
    r.raise_for_status()
    series = r.json()["properties"]["timeseries"]
    start = datetime.fromisoformat(series[0]["time"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(series[-1]["time"].replace("Z", "+00:00"))
    hours = int((end - start).total_seconds() // 3600) + 1
    times = [start + timedelta(hours=i) for i in range(hours)]
    wind, rain, snow = [0.0] * hours, [0.0] * hours, [0.0] * hours
    for i, row in enumerate(series):
        t = datetime.fromisoformat(row["time"].replace("Z", "+00:00"))
        idx = int((t - start).total_seconds() // 3600)
        inst = row["data"]["instant"]["details"]
        temp = inst.get("air_temperature", 10.0)
        nxt = row["data"].get("next_1_hours")
        span = 1
        if nxt is None:
            nxt = row["data"].get("next_6_hours")
            span = 6
        precip = ((nxt or {}).get("details", {}).get("precipitation_amount") or 0.0) / span
        nxt_idx = int((datetime.fromisoformat(series[i + 1]["time"].replace("Z", "+00:00")) - start).total_seconds() // 3600) if i + 1 < len(series) else idx + 1
        for j in range(idx, min(max(nxt_idx, idx + 1), hours)):
            wind[j] = inst.get("wind_speed", 0.0) * MS_TO_MPH
            if temp <= 1.0:
                snow[j] = precip / 10.0 / CM_PER_INCH * 10.0  # 10:1 snow ratio, cm of snow per mm water
            else:
                rain[j] = precip / MM_PER_INCH
    return {"times": times, "wind": wind, "rain": rain, "snow": snow}


def _metno_many(keys):
    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(_metno_one, keys))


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
        data, last = None, None
        for attempt in range(RETRIES):
            try:
                r = requests.get(FORECAST, params=params, timeout=TIMEOUT)
                if r.status_code == 429 or r.status_code >= 500:
                    last = f"HTTP {r.status_code}"
                    time.sleep(1.5 * (attempt + 1))
                    continue
                r.raise_for_status()
                data = r.json()
                break
            except (requests.RequestException, ValueError) as exc:
                last = str(exc)
                time.sleep(1.5 * (attempt + 1))
        if data is None:
            # Open-Meteo throttles shared hosting IPs; fall back to MET Norway.
            try:
                for k, entry in zip(chunk, _metno_many(chunk)):
                    cache.set(f"wx:{k[0]}:{k[1]}", entry, 15 * 60)
                    result[k] = entry
            except (requests.RequestException, ValueError, KeyError) as exc:
                raise RuntimeError(f"weather lookup failed: {last}; fallback failed: {exc}") from exc
            continue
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
