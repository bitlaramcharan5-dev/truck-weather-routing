import json
from datetime import datetime, timezone

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import geo, service

MAX_LOAD_LB = 100000


def _error(message, status=400):
    return JsonResponse({"error": message}, status=status)


def _parse_point(value, name):
    try:
        lat, lon = float(value["lat"]), float(value["lon"])
    except (TypeError, KeyError, ValueError):
        raise ValueError(f"{name} needs lat and lon")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError(f"{name} coordinates are out of range")
    return (lat, lon)


@require_GET
def health_view(request):
    return JsonResponse({"ok": True})


@require_GET
def geocode_view(request):
    q = request.GET.get("q", "").strip()
    if len(q) < 2:
        return _error("q is required")
    try:
        return JsonResponse({"results": geo.geocode(q)})
    except geo.UpstreamError as exc:
        return _error(str(exc), 502)


@csrf_exempt
@require_POST
def plan_view(request):
    try:
        body = json.loads(request.body or b"{}")
        origin = _parse_point(body.get("origin"), "origin")
        destination = _parse_point(body.get("destination"), "destination")
        load_lb = float(body.get("load_lb"))
        depart = datetime.fromisoformat(str(body.get("departure")).replace("Z", "+00:00"))
    except (ValueError, TypeError) as exc:
        return _error(f"invalid input: {exc}")
    if not 0 <= load_lb <= MAX_LOAD_LB:
        return _error(f"load_lb must be between 0 and {MAX_LOAD_LB}")
    if depart.tzinfo is None:
        depart = depart.replace(tzinfo=timezone.utc)
    depart = depart.astimezone(timezone.utc)
    try:
        return JsonResponse(service.plan(origin, destination, depart, load_lb))
    except geo.UpstreamError as exc:
        return _error(str(exc), 502)
    except RuntimeError as exc:
        return _error(str(exc), 502)
