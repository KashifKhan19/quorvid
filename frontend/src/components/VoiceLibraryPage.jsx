import { useEffect, useState } from "react";
import { api } from "../api";
import Card from "./Card";
import GlyphBubble from "./GlyphBubble";

function pill(text) {
  return (
    <span
      key={text}
      style={{
        fontSize: 10.5, fontWeight: 600, padding: "2px 8px", borderRadius: 999,
        background: "var(--bg-elevated)", color: "var(--text-dim)", border: "1px solid var(--border)",
      }}
    >
      {text}
    </span>
  );
}

export default function VoiceLibraryPage() {
  const [eligibility, setEligibility] = useState(null);
  const [voices, setVoices] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");

  useEffect(() => {
    api.voiceCloningEligibility().then(setEligibility).catch(() => setEligibility({ configured: false }));
    api.libraryVoices().then(setVoices).catch(() => {}).finally(() => setLoading(false));
  }, []);

  const filtered = voices.filter((v) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    const hay = [v.name, ...Object.values(v.labels || {})].join(" ").toLowerCase();
    return hay.includes(q);
  });

  if (!eligibility) return <div style={{ color: "var(--text-faint)" }}>Checking voice library...</div>;

  if (!eligibility.configured) {
    return (
      <Card style={{ textAlign: "center", padding: 60, color: "var(--text-faint)" }}>
        <GlyphBubble name="book" style={{ marginBottom: 12 }} />
        <div style={{ fontSize: 15, fontWeight: 600, color: "var(--text)", marginBottom: 6 }}>The voice library isn't available right now</div>
        <div style={{ fontSize: 13, maxWidth: 420, margin: "0 auto" }}>
          This feature is temporarily unavailable. Please check back soon.
        </div>
      </Card>
    );
  }

  return (
    <div>
      <div>
        <h3 style={{ fontSize: 16, marginBottom: 4 }}>Voice library</h3>
        <p style={{ fontSize: 13, color: "var(--text-faint)", marginBottom: 14 }}>
          Ready-made high-quality voices — no cloning needed. Every voice below is immediately
          selectable in the Voice picker on Create and Script to Audio, under "Voice library".
        </p>
      </div>
      {eligibility.can_use_library === false && (
        <div style={{ fontSize: 12.5, color: "var(--danger)", background: "rgba(248,113,113,0.08)", padding: "8px 12px", borderRadius: 8, marginBottom: 14 }}>
          You can preview these voices, but they aren't available for narration right now. Please check back soon.
        </div>
      )}
      <input
        type="text"
        placeholder="Search by name, gender, accent..."
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        style={{ maxWidth: 320, marginBottom: 16 }}
      />
      {loading ? (
        <div style={{ fontSize: 12.5, color: "var(--text-faint)" }}>Loading voices...</div>
      ) : filtered.length === 0 ? (
        <div style={{ fontSize: 12.5, color: "var(--text-faint)" }}>No voices found.</div>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 12 }}>
          {filtered.map((v) => (
            <Card key={v.voice_id} style={{ padding: 14, display: "flex", flexDirection: "column", gap: 8 }}>
              <div style={{ fontSize: 13.5, fontWeight: 600 }}>{v.name}</div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 5 }}>
                {v.labels?.gender && pill(v.labels.gender)}
                {v.labels?.accent && pill(v.labels.accent)}
                {v.labels?.age && pill(v.labels.age.replace(/_/g, " "))}
                {v.labels?.use_case && pill(v.labels.use_case.replace(/_/g, " "))}
              </div>
              {v.preview_url && <audio src={v.preview_url} controls style={{ width: "100%", height: 32 }} />}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
