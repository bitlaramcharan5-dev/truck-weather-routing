"""Geocoding, routing and geometry helpers (free third-party APIs, no keys)."""
import math

import requests

NOMINATIM = "https://nominatim.openstreetmap.org/search"
OPEN_METEO_GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"
OSRM = "https://router.project-osrm.org/route/v1/driving"
HEADERS = {"User-Agent": "truck-weather-routing-assessment/1.0"}
TIMEOUT = 25
EARTH_RADIUS_MI = 3958.8


class UpstreamError(Exception):
    pass


def haversine_mi(a, b):
    """Distance in miles between two (lat, lon) points."""
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(math.sqrt(h))


def geocode(query):
    """Return [{label, lat, lon}] for a free-text place."""
    try:
        r = requests.get(
            NOMINATIM,
            params={"q": query, "format": "json", "limit": 5, "countrycodes": "us,ca,mx"},
            headers=HEADERS,
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        hits = [{"label": h["display_name"], "lat": float(h["lat"]), "lon": float(h["lon"])} for h in r.json()]
        if hits:
            return hits
    except (requests.RequestException, ValueError, KeyError):
        pass  # fall back to Open-Meteo's city search
    try:
        r = requests.get(OPEN_METEO_GEOCODE, params={"name": query, "count": 5}, timeout=TIMEOUT)
        r.raise_for_status()
        return [
            {
                "label": ", ".join(p for p in (h.get("name"), h.get("admin1"), h.get("country")) if p),
                "lat": h["latitude"],
                "lon": h["longitude"],
            }
            for h in r.json().get("results", [])
        ]
    except (requests.RequestException, ValueError) as exc:
        raise UpstreamError(f"geocoding failed: {exc}") from exc


def _osrm(points, alternatives):
    path = ";".join(f"{lon},{lat}" for lat, lon in points)
    try:
        r = requests.get(
            f"{OSRM}/{path}",
            params={"alternatives": alternatives, "overview": "full", "geometries": "geojson", "steps": "false"},
            headers=HEADERS,
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        data = r.json()
    except (requests.RequestException, ValueError) as exc:
        raise UpstreamError(f"routing failed: {exc}") from exc
    if data.get("code") != "Ok" or not data.get("routes"):
        return []
    routes = []
    for route in data["routes"]:
        coords = [(lat, lon) for lon, lat in route["geometry"]["coordinates"]]
        routes.append({"coords": coords, "distance_mi": route["distance"] / 1609.344, "duration_s": route["duration"]})
    return routes


def _is_distinct(route, others):
    """A route counts as new if it is not nearly the same length and shape as one we have."""
    for o in others:
        if abs(route["distance_mi"] - o["distance_mi"]) / o["distance_mi"] < 0.01:
            mid = route["coords"][len(route["coords"]) // 2]
            if haversine_mi(mid, o["coords"][len(o["coords"]) // 2]) < 5:
                return False
    return True


def fetch_routes(origin, destination, max_routes=3):
    """Up to `max_routes` distinct driving routes. Points are (lat, lon).

    OSRM often returns fewer than three alternatives, so when it does we ask for
    routes through waypoints pushed off the straight line to either side.
    Returns [{coords: [(lat, lon), ...], distance_mi, duration_s}].
    """
    routes = _osrm([origin, destination], max_routes)
    if not routes:
        raise UpstreamError("no drivable route found between those places")
    routes = routes[:max_routes]
    if len(routes) < max_routes:
        mid = ((origin[0] + destination[0]) / 2, (origin[1] + destination[1]) / 2)
        dlat, dlon = destination[0] - origin[0], destination[1] - origin[1]
        for sign in (1, -1):
            for scale in (0.10, 0.20):
                if len(routes) >= max_routes:
                    break
                via = (mid[0] - sign * dlon * scale, mid[1] + sign * dlat * scale)
                for cand in _osrm([origin, via, destination], 1)[:1]:
                    if _is_distinct(cand, routes) and cand["distance_mi"] < routes[0]["distance_mi"] * 1.6:
                        routes.append(cand)
    return routes


def cumulative_miles(coords):
    total, out = 0.0, [0.0]
    for a, b in zip(coords, coords[1:]):
        total += haversine_mi(a, b)
        out.append(total)
    return out


def point_at(coords, cum, mile):
    """Interpolate the (lat, lon) located `mile` miles along the polyline."""
    if mile <= 0:
        return coords[0]
    if mile >= cum[-1]:
        return coords[-1]
    lo, hi = 0, len(cum) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if cum[mid] <= mile:
            lo = mid
        else:
            hi = mid
    span = cum[hi] - cum[lo] or 1e-9
    f = (mile - cum[lo]) / span
    return (coords[lo][0] + f * (coords[hi][0] - coords[lo][0]), coords[lo][1] + f * (coords[hi][1] - coords[lo][1]))


def sample_interval_mi(distance_mi):
    """Checkpoint spacing: 10 mi for short trips, 25 mi for medium, 50 mi for long."""
    if distance_mi <= 100:
        return 10
    if distance_mi <= 500:
        return 25
    return 50


def checkpoints(coords, distance_mi):
    """Checkpoint miles along the route, always including start and finish."""
    cum = cumulative_miles(coords)
    geo_total = cum[-1]
    step = sample_interval_mi(distance_mi)
    miles = [0.0]
    m = step
    while m < geo_total - 1e-6:
        miles.append(float(m))
        m += step
    miles.append(geo_total)
    return [(mi, point_at(coords, cum, mi)) for mi in miles], geo_total
