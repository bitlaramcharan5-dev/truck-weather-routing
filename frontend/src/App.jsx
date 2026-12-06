import { useState } from "react";
import { planTrip } from "./api.js";
import MapView, { Legend } from "./MapView.jsx";
import PlaceInput from "./PlaceInput.jsx";
import { COLORS, ROUTE_COLORS } from "./risk.js";

const pad = (n) => String(n).padStart(2, "0");
function defaultDeparture() {
  const d = new Date(Date.now() + 3600 * 1000);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:00`;
}
const fmt = (iso) => new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

export default function App() {
  const [origin, setOrigin] = useState(null);
  const [destination, setDestination] = useState(null);
  const [departure, setDeparture] = useState(defaultDeparture());
  const [load, setLoad] = useState(35000);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [selectedId, setSelectedId] = useState(0);
  const [hour, setHour] = useState(0);
  const [showHeat, setShowHeat] = useState(true);

  async function submit(e) {
    e.preventDefault();
    if (!origin || !destination) {
      setError("Pick an origin and a destination from the matches first.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const data = await planTrip({
        origin,
        destination,
        departure: new Date(departure).toISOString(),
        load_lb: Number(load),
      });
      setResult(data);
      setSelectedId(data.recommended_id);
      setHour(0);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const selected = result?.routes.find((r) => r.id === selectedId);

  return (
    <div className="layout">
      <aside className="panel">
        <h1>Weather-aware truck routing</h1>
        <form onSubmit={submit}>
          <PlaceInput label="Origin" value={origin} onChange={setOrigin} />
          <PlaceInput label="Destination" value={destination} onChange={setDestination} />
          <label className="field">
            <span>Departure (your local time)</span>
            <input type="datetime-local" value={departure} onChange={(e) => setDeparture(e.target.value)} required />
          </label>
          <label className="field">
            <span>Load weight (lb)</span>
            <input type="number" min="0" max="100000" step="500" value={load} onChange={(e) => setLoad(e.target.value)} required />
          </label>
          <button className="primary" disabled={loading}>
            {loading ? "Planning..." : "Plan routes"}
          </button>
        </form>
        {error && <p className="err box">{error}</p>}

        {result && (
          <>
            <p className="summary">{result.explanation}</p>
            <div className="cards">
              {result.routes.map((r) => (
                <button
                  key={r.id}
                  className={`card ${r.id === selectedId ? "active" : ""}`}
                  style={{ borderLeftColor: ROUTE_COLORS[r.id % 3] }}
                  onClick={() => setSelectedId(r.id)}
                >
                  <strong>
                    {r.name} {r.id === result.recommended_id && <em className="badge">Recommended</em>}
                  </strong>
                  <span>
                    {r.distance_mi} mi, {r.duration_h} h, arrive {fmt(r.arrival)}
                  </span>
                  <span>
                    Severe+ {r.severe_miles} mi, High {r.high_miles} mi, avg risk {r.avg_risk}
                  </span>
                  {r.has_no_travel && <span className="err">Has a No Travel stretch</span>}
                  {r.beyond_forecast && <span className="warn">Part of this trip is past the forecast window</span>}
                </button>
              ))}
            </div>

            {selected && (
              <div className="table-wrap">
                <h2>{selected.name} checkpoints</h2>
                <table>
                  <thead>
                    <tr>
                      <th>Mile</th>
                      <th>ETA</th>
                      <th>Wind</th>
                      <th>Rain</th>
                      <th>Snow</th>
                      <th>Risk</th>
                    </tr>
                  </thead>
                  <tbody>
                    {selected.checkpoints.map((c) => (
                      <tr key={c.mile}>
                        <td>{c.mile}</td>
                        <td>{fmt(c.eta)}</td>
                        <td>{c.wind_mph} mph</td>
                        <td>{c.rain_in_hr}</td>
                        <td>{c.snow_in_hr}</td>
                        <td>
                          <span className="pill" style={{ background: COLORS[c.level] }}>
                            {c.level_name}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </aside>

      <main className="mapwrap">
        <MapView result={result} selectedId={selectedId} onSelect={setSelectedId} hour={hour} showHeat={showHeat} />
        {result && (
          <div className="slider">
            <label>
              <input type="checkbox" checked={showHeat} onChange={(e) => setShowHeat(e.target.checked)} /> Weather heatmap
            </label>
            <input type="range" min="0" max="48" value={hour} onChange={(e) => setHour(Number(e.target.value))} />
            <span>
              +{hour} h ({fmt(result.heatmap.hours[hour])})
            </span>
            <Legend />
          </div>
        )}
      </main>
    </div>
  );
}
