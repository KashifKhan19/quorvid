import { useState } from "react";
import { api, mediaUrl } from "../api";
import Icon from "./Icon";
import CostHint from "./billing/CostHint";

/** Make a YouTube-style thumbnail for a finished video: pick a background (AI image or the
 *  video's own best frame), optionally edit the hook text, get a ready-to-upload JPG. */
export default function ThumbnailMaker({ jobId, defaultAspect }) {
  const [text, setText] = useState("");
  const [source, setSource] = useState("frame");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [results, setResults] = useState([]);

  async function make() {
    setBusy(true);
    setError(null);
    try {
      const r = await api.makeThumbnail(jobId, { text: text.trim() || undefined, source, aspect_ratio: defaultAspect });
      setResults((prev) => [r, ...prev]);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const seg = (active) => ({
    padding: "6px 12px", borderRadius: 8, fontSize: 12.5, fontWeight: 600, cursor: "pointer",
    border: active ? "1.5px solid var(--accent)" : "1px solid var(--border)",
    background: active ? "rgba(124,92,255,0.10)" : "var(--bg-elevated)",
    color: active ? "var(--text)" : "var(--text-dim)",
  });

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10, padding: 12, borderRadius: 10, background: "var(--bg-elevated)", border: "1px solid var(--border)" }}>
      <div style={{ fontSize: 12, fontWeight: 700, color: "var(--text-dim)", display: "flex", alignItems: "center", gap: 6 }}>
        <Icon name="image" size={14} /> Thumbnail maker
      </div>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <button type="button" style={seg(source === "frame")} onClick={() => setSource("frame")}>From my video (free)</button>
        <button type="button" style={seg(source === "ai")} onClick={() => setSource("ai")}>AI-generated image</button>
      </div>
      <input
        type="text" value={text} maxLength={60} onChange={(e) => setText(e.target.value)}
        placeholder="Hook text (leave blank and we'll write one)"
      />
      {source === "ai" && <CostHint feature="thumbnail" />}
      <button type="button" className="btn btn-primary" onClick={make} disabled={busy} style={{ alignSelf: "flex-start" }}>
        {busy ? "Making..." : "Make thumbnail"}
      </button>
      {error && <div style={{ color: "var(--danger)", fontSize: 12.5 }}>{error}</div>}
      {results.map((r, i) => (
        <div key={r.url} style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <img src={mediaUrl(r.url)} alt={`Thumbnail: ${r.text}`} style={{ width: "100%", maxHeight: 280, objectFit: "contain", borderRadius: 8, background: "#000" }} />
          <div style={{ display: "flex", gap: 10, alignItems: "center", fontSize: 12, color: "var(--text-faint)" }}>
            <span>{r.text}</span>
            {r.charged > 0 && <span>· {r.charged} credits</span>}
            <a href={mediaUrl(r.url)} download={`thumbnail-${i + 1}.jpg`} style={{ marginLeft: "auto", color: "var(--accent)", fontWeight: 600, textDecoration: "none" }}>
              Download JPG ↓
            </a>
          </div>
          {r.note && <div style={{ fontSize: 12, color: "var(--text-faint)" }}>{r.note}</div>}
        </div>
      ))}
    </div>
  );
}
