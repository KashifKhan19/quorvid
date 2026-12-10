import { useEffect, useState } from "react";
import { api, mediaUrl, API_BASE } from "../api";
import Card from "./Card";
import GlyphBubble from "./GlyphBubble";
import CostHint from "./billing/CostHint";
import Field from "./Field";
import StatusBadge from "./StatusBadge";

const btnPrimary = {
  padding: "12px 20px",
  borderRadius: 10,
  border: "none",
  background: "var(--accent-gradient)",
  color: "#fff",
  fontWeight: 650,
  fontSize: 14.5,
  boxShadow: "0 6px 20px rgba(124,92,255,0.28)",
};

function formatDuration(s) {
  const m = Math.floor(s / 60);
  const sec = Math.round(s % 60);
  return m > 0 ? `${m}m ${sec}s` : `${sec}s`;
}

async function pollAvatarJob(id, onUpdate) {
  while (true) {
    const res = await fetch(`${API_BASE}/api/avatar/${id}`);
    if (!res.ok) throw new Error("Lost track of the avatar job.");
    const data = await res.json();
    onUpdate(data);
    if (data.status === "completed" || data.status === "failed") return data;
    await new Promise((r) => setTimeout(r, 2000));
  }
}

export default function AvatarPage() {
  const [configured, setConfigured] = useState(true); // assume yes until the credits check says otherwise
  const [credits, setCredits] = useState(null);
  const [script, setScript] = useState("");
  const [voiceId, setVoiceId] = useState("en-US-JennyNeural");
  const [voices, setVoices] = useState([]);
  const [presets, setPresets] = useState([]);
  const [presetsLoading, setPresetsLoading] = useState(true);
  const [selectedImageUrl, setSelectedImageUrl] = useState(null);
  const [customUrl, setCustomUrl] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [jobs, setJobs] = useState([]);
  const generating = jobs.length > 0 && !["completed", "failed"].includes(jobs[0].status);

  useEffect(() => {
    api.avatarVoices().then(setVoices).catch(() => {});
    api.avatarCredits()
      .then((c) => {
        setConfigured(c.configured);
        setCredits(c.remaining);
      })
      .catch(() => {});
    api.avatarPresets()
      .then(setPresets)
      .catch(() => {})
      .finally(() => setPresetsLoading(false));
  }, []);

  const effectiveImageUrl = selectedImageUrl || customUrl.trim();

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    if (!script.trim()) return setError("Write what the avatar should say.");
    if (!effectiveImageUrl) return setError("Pick a stock presenter photo or paste an image URL.");

    setSubmitting(true);
    try {
      const record = await api.generateAvatar({
        script: script.trim(),
        source_image_url: effectiveImageUrl,
        voice_id: voiceId,
      });
      setJobs((prev) => [record, ...prev]);
      pollAvatarJob(record.id, (updated) => {
        setJobs((prev) => prev.map((j) => (j.id === updated.id ? updated : j)));
      })
        .catch((e) => {
          setJobs((prev) => prev.map((j) => (j.id === record.id ? { ...j, status: "failed", error: e.message } : j)));
        })
        .finally(() => {
          api.avatarCredits().then((c) => setCredits(c.remaining)).catch(() => {});
        });
    } catch (e) {
      setError(e.message);
    } finally {
      setSubmitting(false);
    }
  }

  if (!configured) {
    return (
      <Card style={{ textAlign: "center", padding: 60, color: "var(--text-faint)" }}>
        <GlyphBubble name="smile" style={{ marginBottom: 12 }} />
        <div style={{ fontSize: 15, fontWeight: 600, color: "var(--text)", marginBottom: 6 }}>Avatar videos aren't available right now</div>
        <div style={{ fontSize: 13, maxWidth: 420, margin: "0 auto" }}>
          This feature is temporarily unavailable. Please check back soon.
        </div>
      </Card>
    );
  }

  return (
    <div className="split-layout">
      <Card>
        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <div>
            <h3 style={{ fontSize: 16, marginBottom: 4 }}>Avatar video</h3>
            <p style={{ fontSize: 13, color: "var(--text-faint)" }}>
              A talking-head presenter video: pick a face, write a script, get a lip-synced
              video back. Each generation uses avatar-generation credits — not free like the
              rest of the app's features.
              {credits != null && (
                <span style={{ display: "block", marginTop: 6, fontWeight: 600, color: credits <= 2 ? "var(--danger)" : "var(--text-dim)" }}>
                  {credits} credit{credits === 1 ? "" : "s"} remaining
                </span>
              )}
            </p>
          </div>

          <Field label="Script" hint="Keep it concise — this is what the avatar will say out loud.">
            <textarea
              rows={5}
              placeholder="Hi, I'm here to walk you through today's update..."
              value={script}
              onChange={(e) => setScript(e.target.value)}
            />
          </Field>

          <Field label="Face" hint="Pick a stock presenter photo, or paste a public image URL of your own (the photo must be reachable at a public URL — a local file path won't work).">
            {presetsLoading ? (
              <div style={{ fontSize: 12, color: "var(--text-faint)" }}>Loading stock presenters...</div>
            ) : presets.length > 0 ? (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
                {presets.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => {
                      setSelectedImageUrl(p.image_url);
                      setCustomUrl("");
                    }}
                    style={{
                      width: 64, height: 64, borderRadius: 8, padding: 0, overflow: "hidden",
                      border: selectedImageUrl === p.image_url ? "2.5px solid var(--accent)" : "1px solid var(--border)",
                      backgroundImage: `url(${p.thumb_url})`, backgroundSize: "cover", backgroundPosition: "center top",
                      cursor: "pointer",
                    }}
                    aria-label="Pick this presenter"
                  />
                ))}
              </div>
            ) : (
              <div style={{ fontSize: 12, color: "var(--text-faint)", marginBottom: 10 }}>
                No ready-made presenters are available right now — paste a link to your own photo below.
              </div>
            )}
            <input
              type="text"
              placeholder="https://... (a public URL to a face photo)"
              value={customUrl}
              onChange={(e) => {
                setCustomUrl(e.target.value);
                setSelectedImageUrl(null);
              }}
            />
          </Field>

          <Field label="Voice">
            <select value={voiceId} onChange={(e) => setVoiceId(e.target.value)}>
              {voices.map((v) => (
                <option key={v.voice_id} value={v.voice_id}>
                  {v.label}
                </option>
              ))}
            </select>
          </Field>

          {error && <div style={{ color: "var(--danger)", fontSize: 13 }}>{error}</div>}

          <button type="submit" disabled={submitting || generating} style={{ ...btnPrimary, opacity: submitting || generating ? 0.7 : 1, alignSelf: "flex-start" }}>
            {submitting ? "Starting..." : generating ? "Generating avatar video..." : "Generate avatar video"}
          </button>
          <CostHint feature="avatar" />
        </form>
      </Card>

      <Card style={{ position: "sticky", top: 20, minHeight: 300 }}>
        {jobs.length === 0 ? (
          <div
            style={{
              display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center",
              height: 260, gap: 10, color: "var(--text-faint)", textAlign: "center",
            }}
          >
            <GlyphBubble name="smile" />
            <div style={{ fontSize: 13.5 }}>Your avatar video will appear here</div>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            {jobs.map((j) => (
              <div key={j.id} style={{ display: "flex", flexDirection: "column", gap: 8, paddingBottom: 14, borderBottom: "1px solid var(--border-soft)" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span style={{ fontSize: 12.5, color: "var(--text-dim)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", maxWidth: 260 }}>
                    {j.request?.script || "Avatar video"}
                  </span>
                  <StatusBadge status={j.status} />
                </div>

                {j.status === "completed" ? (
                  <>
                    <video src={mediaUrl(j.output_url)} poster={mediaUrl(j.thumbnail_url)} controls style={{ width: "100%", borderRadius: 8, background: "#000", display: "block" }} />
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 11.5, color: "var(--text-faint)" }}>
                      <span>{j.duration_seconds ? formatDuration(j.duration_seconds) : ""}</span>
                      <a href={mediaUrl(j.output_url)} download style={{ color: "var(--accent)", fontWeight: 600, textDecoration: "none" }}>
                        Download ↓
                      </a>
                    </div>
                  </>
                ) : j.status === "failed" ? (
                  <div style={{ fontSize: 12.5, color: "var(--danger)" }}>{j.error || "Something went wrong."}</div>
                ) : (
                  <div style={{ fontSize: 12, color: "var(--text-faint)" }}>{j.message || "Queued..."}</div>
                )}
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
