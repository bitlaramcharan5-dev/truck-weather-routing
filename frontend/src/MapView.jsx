import { useEffect, useMemo } from "react";
import { CircleMarker, MapContainer, Polyline, Popup, TileLayer, Tooltip, useMap } from "react-leaflet";
import { COLORS, LEVELS, ROUTE_COLORS } from "./risk.js";

function FitBounds({ routes }) {
  const map = useMap();
  useEffect(() => {
    const pts = routes.flatMap((r) => r.geometry);
    if (pts.length) map.fitBounds(pts, { padding: [30, 30] });
  }, [routes, map]);
  return null;
}

const fmt = (iso) => new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

export default function MapView({ result, selectedId, onSelect, hour, showHeat }) {
  const cells = result?.heatmap.cells ?? [];
  // Heat circles are cheap canvas shapes; recompute colors only when the slider moves.
  const heat = useMemo(
    () => cells.map((c, i) => ({ key: i, lat: c.lat, lon: c.lon, level: c.levels[hour] })),
    [cells, hour]
  );
  const routes = result?.routes ?? [];
  const selected = routes.find((r) => r.id === selectedId);

  return (
    <MapContainer center={[39, -96]} zoom={4} preferCanvas className="map">
      <TileLayer
        attribution="&copy; OpenStreetMap contributors &copy; CARTO"
        url="https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png"
        subdomains="abcd"
      />
      {result && <FitBounds routes={routes} />}
      {showHeat &&
        heat.map((h) => (
          <CircleMarker
            key={h.key}
            center={[h.lat, h.lon]}
            radius={26}
            pathOptions={{ stroke: false, fillColor: COLORS[h.level], fillOpacity: h.level === 0 ? 0.18 : 0.35 }}
            interactive={false}
          />
        ))}
      {routes.map((r) => (
        <Polyline
          key={r.id}
          positions={r.geometry}
          pathOptions={{
            color: ROUTE_COLORS[r.id % 3],
            weight: r.id === selectedId ? 7 : 4,
            opacity: r.id === selectedId ? 0.95 : 0.55,
            dashArray: r.id === result.recommended_id ? null : "8 6",
          }}
          eventHandlers={{ click: () => onSelect(r.id) }}
        >
          <Tooltip sticky>
            {r.name}
            {r.id === result.recommended_id ? " (recommended)" : ""}
          </Tooltip>
        </Polyline>
      ))}
      {selected &&
        selected.checkpoints.map((c) => (
          <CircleMarker
            key={c.mile}
            center={[c.lat, c.lon]}
            radius={6}
            pathOptions={{ color: "#fff", weight: 1.5, fillColor: COLORS[c.level], fillOpacity: 1 }}
          >
            <Popup>
              <strong>{c.level_name}</strong> at mile {c.mile}
              <br />
              ETA {fmt(c.eta)}
              <br />
              Wind {c.wind_mph} mph, rain {c.rain_in_hr} in/hr, snow {c.snow_in_hr} in/hr
            </Popup>
          </CircleMarker>
        ))}
    </MapContainer>
  );
}

export function Legend() {
  return (
    <div className="legend">
      {LEVELS.map((l, i) => (
        <span key={l}>
          <i style={{ background: COLORS[i] }} />
          {l}
        </span>
      ))}
    </div>
  );
}
