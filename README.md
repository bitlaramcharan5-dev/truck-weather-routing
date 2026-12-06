# Weather-aware truck routing

React + Django app that helps a truck driver pick the safest of three routes based on weather, load weight and travel time.

## How it works

1. The driver enters origin, destination, departure time and load weight.
2. The backend asks OSRM for up to 3 driving routes. If OSRM returns fewer, it adds routes through waypoints pushed off the straight line and keeps only distinct ones.
3. Each route gets checkpoints every 10 mi (trips up to 100 mi), 25 mi (up to 500 mi) or 50 mi (longer).
4. Each checkpoint gets an ETA (departure plus route time scaled by 1.15 for a truck). The hourly Open-Meteo forecast for that hour gives wind (mph), rain (in/hr) and snowfall (in/hr).
5. Risk is classified with the brief's table, then the load rules raise the wind result.
6. The best route is chosen in this order: no No-Travel stretch, fewest Severe miles, fewest High miles, lowest average risk, shortest time.
7. The map shows all routes, the checkpoints of the selected route (click for ETA and weather), and a weather heatmap along the corridor with a 0 to 48 hour slider.

## Risk rules (`backend/planner/risk.py`)

Levels: Low, Moderate, High, Severe, No Travel.

| Condition | Moderate | High | Severe | No Travel |
|---|---|---|---|---|
| Wind (mph) | 25 | 35 | 45 | 55 or more |
| Rain (in/hr) | 0.10 | 0.25 | 0.50 | above 1.00 |
| Snow (in/hr) | 0.5 | 1.0 | 2.0 | above 3.0 |

Load rules: wind 55 mph or more is No Travel for any load. Wind 45 to 54 with more than 30,000 lb is No Travel. Wind 35 to 44 with more than 40,000 lb is at least Severe.

Choices where the brief is ambiguous: a value equal to a band's lower bound goes in the higher band (25 mph is Moderate). Each checkpoint stands for the stretch up to the next checkpoint when counting miles per level. Severe miles in the ranking count Severe plus No Travel.

## Free third-party services (no API keys)

- Routing: OSRM public demo server
- Geocoding: Nominatim, with Open-Meteo geocoding as a fallback
- Weather: Open-Meteo hourly forecast (up to 7 days), cached for 15 minutes; falls back to MET Norway when Open-Meteo throttles the host

Public demo servers have fair-use limits. Forecasts past 7 days are not available; the UI flags trips that run past the window.

## Run locally

```bash
cd frontend && npm install && npm run build      # builds into frontend/dist
cd ../backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python manage.py test                             # risk, sampling and ranking tests
gunicorn truckroute.wsgi --timeout 90             # http://127.0.0.1:8000
```

For front-end development run `npm run dev` in `frontend` (it proxies `/api` to port 8000) and `python manage.py runserver` in `backend`.

## Deploy

`render.yaml` deploys the Django app on Render's free plan. The built React app (`frontend/dist`) is committed so the host only needs Python; Django serves it with WhiteNoise.

## API

- `GET /api/geocode?q=` returns `{results: [{label, lat, lon}]}`
- `POST /api/plan` with `{origin: {lat, lon}, destination: {lat, lon}, departure: ISO time, load_lb}` returns routes, checkpoints, the recommended route id, an explanation and the heatmap grid.
- `GET /api/health`

## Limits

- OSRM times are for cars; the 1.15 truck factor is a rough estimate. There is no truck-restriction routing (height, weight, hazmat).
- Wind uses the 10 m hourly mean from the forecast, not gusts.
- Rain and snowfall are hourly totals converted to inches per hour.
