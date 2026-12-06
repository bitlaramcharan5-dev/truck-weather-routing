"""Plan routes: sample weather at ETAs, score risk, recommend, build heatmap."""
from datetime import timedelta

from . import geo, risk, weather

TRUCK_SPEED_FACTOR = 1.15  # OSRM times are for cars; trucks are slower
HEATMAP_HOURS = 48
HEATMAP_SPACING_MI = 50


def _score_route(index, route, depart, load_lb, forecast):
    cps, geo_total = geo.checkpoints(route["coords"], route["distance_mi"])
    duration_s = route["duration_s"] * TRUCK_SPEED_FACTOR
    out, beyond_any = [], False
    for i, (mile, point) in enumerate(cps):
        eta = depart + timedelta(seconds=duration_s * (mile / geo_total if geo_total else 0))
        wind, rain, snow, beyond = weather.conditions_at(forecast, point, eta)
        beyond_any = beyond_any or beyond
        level, parts = risk.checkpoint_risk(wind, rain, snow, load_lb)
        # Each checkpoint stands for the stretch up to the next one.
        next_mile = cps[i + 1][0] if i + 1 < len(cps) else mile
        out.append(
            {
                "mile": round(mile, 1),
                "lat": point[0],
                "lon": point[1],
                "eta": eta.isoformat(),
                "wind_mph": round(wind, 1),
                "rain_in_hr": round(rain, 3),
                "snow_in_hr": round(snow, 3),
                "level": level,
                "level_name": risk.LEVEL_NAMES[level],
                "conditions": parts,
                "segment_miles": max(next_mile - mile, 0.0),
            }
        )
    miles_by = {name: 0.0 for name in risk.LEVEL_NAMES}
    weighted = 0.0
    seg_total = sum(c["segment_miles"] for c in out)
    if seg_total == 0:  # single-point trip
        out[-1]["segment_miles"] = seg_total = 1.0
    for c in out:
        miles_by[c["level_name"]] += c["segment_miles"]
        weighted += c["level"] * c["segment_miles"]
    avg_risk = weighted / seg_total
    return {
        "id": index,
        "name": f"Route {index + 1}",
        "distance_mi": round(route["distance_mi"], 1),
        "duration_h": round(duration_s / 3600, 2),
        "arrival": (depart + timedelta(seconds=duration_s)).isoformat(),
        "geometry": [[round(la, 5), round(lo, 5)] for la, lo in route["coords"][:: max(1, len(route["coords"]) // 600)]]
        + [[round(route["coords"][-1][0], 5), round(route["coords"][-1][1], 5)]],
        "checkpoints": out,
        "miles_by_level": {k: round(v, 1) for k, v in miles_by.items()},
        "severe_miles": round(miles_by["Severe"] + miles_by["No Travel"], 1),
        "high_miles": round(miles_by["High"], 1),
        "avg_risk": round(avg_risk, 3),
        "has_no_travel": miles_by["No Travel"] > 0,
        "beyond_forecast": beyond_any,
    }


def recommendation_key(r):
    """Lower is better: no-travel last, then severe, high, average risk, time."""
    return (r["has_no_travel"], r["severe_miles"], r["high_miles"], r["avg_risk"], r["duration_h"])


def pick_best(routes):
    return min(routes, key=recommendation_key)["id"]


def explain(best, routes):
    if len(routes) == 1:
        return f"Only one drivable route was found. {best['name']} has {best['severe_miles']} severe miles and {best['high_miles']} high-risk miles."
    others = [r for r in routes if r["id"] != best["id"]]
    parts = [
        f"{best['name']} is recommended: {best['severe_miles']} severe-or-worse miles, {best['high_miles']} high miles, "
        f"average risk {best['avg_risk']:.2f}, {best['duration_h']} h."
    ]
    for r in others:
        parts.append(
            f"{r['name']}: {r['severe_miles']} severe, {r['high_miles']} high, avg {r['avg_risk']:.2f}, {r['duration_h']} h."
        )
    if best["has_no_travel"]:
        parts.append("Warning: every route has a No Travel stretch at the forecast time. Consider delaying departure.")
    return " ".join(parts)


def _heatmap(routes, depart, load_lb, forecast):
    """Corridor points (every ~50 mi along each route) with 0-48 h risk levels."""
    seen, points = set(), []
    for route in routes:
        cum = geo.cumulative_miles(route["coords"])
        mile = 0.0
        while mile <= cum[-1] + 1:
            p = geo.point_at(route["coords"], cum, mile)
            k = (round(p[0], 1), round(p[1], 1))
            if k not in seen:
                seen.add(k)
                points.append(p)
            mile += HEATMAP_SPACING_MI
    hours = []
    for h in range(HEATMAP_HOURS + 1):
        when = depart + timedelta(hours=h)
        hours.append(when.isoformat())
    cells = []
    for p in points:
        levels = []
        for h in range(HEATMAP_HOURS + 1):
            wind, rain, snow, _ = weather.conditions_at(forecast, p, depart + timedelta(hours=h))
            levels.append(risk.checkpoint_risk(wind, rain, snow, load_lb)[0])
        cells.append({"lat": p[0], "lon": p[1], "levels": levels})
    return {"hours": hours, "cells": cells}


def plan(origin, destination, depart, load_lb):
    raw = geo.fetch_routes(origin, destination)
    all_points = []
    for r in raw:
        cps, _ = geo.checkpoints(r["coords"], r["distance_mi"])
        all_points += [p for _, p in cps]
        cum = geo.cumulative_miles(r["coords"])
        m = 0.0
        while m <= cum[-1] + 1:
            all_points.append(geo.point_at(r["coords"], cum, m))
            m += HEATMAP_SPACING_MI
    forecast = weather.fetch_hourly(all_points)
    routes = [_score_route(i, r, depart, load_lb, forecast) for i, r in enumerate(raw)]
    best_id = pick_best(routes)
    best = next(r for r in routes if r["id"] == best_id)
    return {
        "routes": routes,
        "recommended_id": best_id,
        "explanation": explain(best, routes),
        "heatmap": _heatmap(raw, depart, load_lb, forecast),
        "assumptions": {
            "truck_speed_factor": TRUCK_SPEED_FACTOR,
            "sample_interval_rule": "10 mi (<=100 mi trips), 25 mi (<=500 mi), 50 mi (longer)",
            "forecast_source": "Open-Meteo hourly wind, rain and snowfall; routing OSRM; geocoding Nominatim",
        },
    }
