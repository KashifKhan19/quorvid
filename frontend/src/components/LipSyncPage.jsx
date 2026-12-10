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

async function pollLipsyncJob(id, onUpdate) {
  while (true) {
    const res = await fetch(`${API_BASE}/api/lipsync/${id}`);
    if (!res.ok) throw new Error("Lost track of the lip-sync job.");
    const data = await res.json();
    onUpdate(data);
    if (data.status === "completed" || data.status === "failed") return data;
    await new Promise((r) => setTimeout(r, 2000));
  }
}

export default function LipSyncPage() {
  const [configured, setConfigured] = useState(true); // assume yes until the check says otherwise
  const [checking, setChecking] = useState(true);
  const [script, setScript] = useState("");
  const [voice, setVoice] = useState("auto");
  const [voices, setVoices] = useState([]);
  const [photo, setPhoto] = useState(null); // {asset_id, filename, url}
  const [uploading, setUploading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [jobs, setJobs] = useState([]);
  const generating = jobs.length > 0 && !["completed", "failed"].includes(jobs[0].status);

  useEffect(() => {
    api.voices().then(setVoices).catch(() => {});
    api.lipsyncConfigured()
      .then((r) => setConfigured(r.configured))
      .catch(() => setConfigured(false))
      .finally(() => setChecking(false));
  }, []);

  async function handlePhotoChange(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setUploading(true);
    try {
      const info = await api.uploadImage(file);
      setPhoto(info);
    } catch (e) {
      setError(e.message);
    } finally {
      setUploading(false);
    }
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    if (!script.trim()) return setError("Write what the avatar should say.");
    if (!photo) return setError("Upload a photo of the face to animate.");

    setSubmitting(true);
    try {
      const record = await api.generateLipsync({
        script: script.trim(),
        source_image_asset_id: photo.asset_id,
        voice,
      });
      setJobs((prev) => [record, ...prev]);
      pollLipsyncJob(record.id, (updated) => {
        setJobs((prev) => prev.map((j) => (j.id === updated.id ? updated : j)));
      }).catch((e) => {
        setJobs((prev) => prev.map((j) => (j.id === record.id ? { ...j, status: "failed", error: e.message } : j)));
      });
    } catch (e) {
      setError(e.message);
    } finally {
      setSubmitting(false);
    }
  }

  if (checking) return <div style={{ color: "var(--text-faint)" }}>Checking setup...</div>;

  if (!configured) {
    return (
      <Card style={{ textAlign: "center", padding: 60, color: "var(--text-faint)" }}>
        <GlyphBubble name="smile" style={{ marginBottom: 12 }} />
        <div style={{ fontSize: 15, fontWeight: 600, color: "var(--text)", marginBottom: 6 }}>Lip Sync isn't available right now</div>
        <div style={{ fontSize: 13, maxWidth: 440, margin: "0 auto" }}>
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
            <h3 style={{ fontSize: 16, marginBottom: 4 }}>Lip-sync avatar</h3>
            <p style={{ fontSize: 13, color: "var(--text-faint)" }}>
              Upload a photo of yourself, write a script, and get a talking video back.
            </p>
          </div>

          <Field label="Your photo" hint="A clear, front-facing photo works best. Only ever animates what you upload here.">
            <input type="file" accept="image/png,image/jpeg,image/webp" disabled={uploading} onChange={handlePhotoChange} />
            {uploading && <div style={{ fontSize: 12, color: "var(--text-faint)", marginTop: 6 }}>Uploading...</div>}
            {photo && (
              <div style={{ marginTop: 10, display: "flex", alignItems: "center", gap: 10 }}>
                <img src={mediaUrl(photo.url)} alt="" style={{ width: 64, height: 64, borderRadius: 8, objectFit: "cover" }} />
                <span style={{ fontSize: 12.5, color: "var(--success)" }}>✓ {photo.filename}</span>
              </div>
            )}
          </Field>

          <Field label="Script" hint="Keep it concise — this is what the avatar will say out loud.">
            <textarea
              rows={5}
              placeholder="Hi, I'm here to walk you through today's update..."
              value={script}
              onChange={(e) => setScript(e.target.value)}
            />
          </Field>

          <Field label="Voice">
            <select value={voice} onChange={(e) => setVoice(e.target.value)}>
              <option value="auto">Auto</option>
              {voices.map((v) => (
                <option key={v.short_name} value={v.short_name}>{v.display_name}</option>
              ))}
            </select>
          </Field>

          {error && <div style={{ color: "var(--danger)", fontSize: 13 }}>{error}</div>}

          <button type="submit" disabled={submitting || generating} style={{ ...btnPrimary, opacity: submitting || generating ? 0.7 : 1, alignSelf: "flex-start" }}>
            {submitting ? "Starting..." : generating ? "Animating..." : "Generate lip-sync video"}
          </button>
          <CostHint feature="lip_sync" />
        </form>
      </Card>

      <Card style={{ position: "sticky", top: 20, minHeight: 300 }}>
        {jobs.length === 0 ? (
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", height: 260, gap: 10, color: "var(--text-faint)", textAlign: "center" }}>
            <GlyphBubble name="smile" />
            <div style={{ fontSize: 13.5 }}>Your lip-sync video will appear here</div>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            {jobs.map((j) => (
              <div key={j.id} style={{ display: "flex", flexDirection: "column", gap: 8, paddingBottom: 14, borderBottom: "1px solid var(--border-soft)" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span style={{ fontSize: 12.5, color: "var(--text-dim)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", maxWidth: 260 }}>
                    {j.request?.script || "Lip-sync video"}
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
