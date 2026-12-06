import { useState } from "react";
import { geocode } from "./api.js";

/** Text box that resolves to a place; the user picks from the matches. */
export default function PlaceInput({ label, value, onChange }) {
  const [text, setText] = useState(value?.label || "");
  const [options, setOptions] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function search() {
    if (text.trim().length < 2) return;
    setBusy(true);
    setError("");
    try {
      const results = await geocode(text.trim());
      setOptions(results);
      if (results.length === 0) setError("No match found");
      if (results.length === 1) pick(results[0]);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  function pick(option) {
    setText(option.label);
    setOptions([]);
    onChange(option);
  }

  return (
    <label className="field">
      <span>{label}</span>
      <div className="place-row">
        <input
          value={text}
          placeholder="City or address"
          onChange={(e) => {
            setText(e.target.value);
            onChange(null);
          }}
          onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), search())}
        />
        <button type="button" onClick={search} disabled={busy}>
          {busy ? "..." : "Find"}
        </button>
      </div>
      {value && <small className="ok">Selected</small>}
      {error && <small className="err">{error}</small>}
      {options.length > 1 && (
        <ul className="options">
          {options.map((o) => (
            <li key={`${o.lat},${o.lon}`}>
              <button type="button" onClick={() => pick(o)}>
                {o.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </label>
  );
}
