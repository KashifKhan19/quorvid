import { useEffect, useState } from "react";
import { api, mediaUrl, API_BASE } from "../api";
import Card from "./Card";
import GlyphBubble from "./GlyphBubble";
import QuoteHint, { useQuote } from "./billing/QuoteHint";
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

async function pollAudioJob(id, onUpdate) {
  while (true) {
    const res = await fetch(`${API_BASE}/api/audio/${id}`);
    if (!res.ok) throw new Error("Lost track of the audio job.");
    const data = await res.json();
    onUpdate(data);
    if (data.status === "completed" || data.status === "failed") return data;
    await new Promise((r) => setTimeout(r, 1200));
  }
}

export default function AudioPage() {
  const [script, setScript] = useState("");
  const [voice, setVoice] = useState("auto");
  const [voices, setVoices] = useState([]);
  const [clonedVoices, setClonedVoices] = useState([]);
  const [libraryVoices, setLibraryVoices] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [jobs, setJobs] = useState([]); // most recent first, live-updated in place
  const quote = useQuote({ kind: "audio", script, voice });
  const generating = jobs.length > 0 && !["completed", "failed"].includes(jobs[0].status);

  useEffect(() => {
    api.voices().then(setVoices).catch(() => {});
    api.clonedVoices().then(setClonedVoices).catch(() => {});
    api.libraryVoices().then(setLibraryVoices).catch(() => {});
  }, []);

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    if (!script.trim()) return setError("Paste or write a script first.");

    setSubmitting(true);
    try {
      const record = await api.generateAudio({ script: script.trim(), voice });
      setJobs((prev) => [record, ...prev]);
      pollAudioJob(record.id, (updated) => {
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

  return (
    <div className="split-layout">
      <Card>
        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <div>
            <h3 style={{ fontSize: 16, marginBottom: 4 }}>Script to audio</h3>
            <p style={{ fontSize: 13, color: "var(--text-faint)" }}>
              Turn any script into natural narration audio — no video. Runs in the background,
              so longer scripts (a few thousand characters) can take a couple of minutes.
            </p>
          </div>

          <Field label="Script" hint="Up to 20,000 characters.">
            <textarea
              rows={12}
              value={script}
              onChange={(e) => setScript(e.target.value)}
              placeholder="Paste or write your script here..."
            />
          </Field>

          <Field label="Voice">
            <select value={voice} onChange={(e) => setVoice(e.target.value)}>
              <option value="auto">{quote?.lines?.[0]?.label?.startsWith("Premium") ? "Premium voice — auto-picked narrator" : "Auto (Andrew — warm, general narrator)"}</option>
              <option value="standard">Standard voice — auto-picked, lower price</option>
              {voices.map((v) => (
                <option key={v.short_name} value={v.short_name}>
                  {v.display_name}
                </option>
              ))}
              {libraryVoices.length > 0 && (
                <optgroup label="Voice library">
                  {libraryVoices.map((v) => (
                    <option key={v.voice_id} value={`elevenlabs:${v.voice_id}`}>
                      {v.name}
                    </option>
                  ))}
                </optgroup>
              )}
              {clonedVoices.length > 0 && (
                <optgroup label="My cloned voices">
                  {clonedVoices.map((v) => (
                    <option key={v.voice_id} value={`elevenlabs:${v.voice_id}`}>
                      🎙️ {v.name}
                    </option>
                  ))}
                </optgroup>
              )}
            </select>
          </Field>

          {error && <div style={{ color: "var(--danger)", fontSize: 13 }}>{error}</div>}

          <button type="submit" disabled={submitting || generating} style={{ ...btnPrimary, opacity: submitting || generating ? 0.7 : 1, alignSelf: "flex-start" }}>
            {submitting ? "Starting..." : generating ? "Generating audio..." : "Generate audio"}
          </button>
          <QuoteHint quote={quote} showFree />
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
            <GlyphBubble name="mic" />
            <div style={{ fontSize: 13.5 }}>Your generated audio will appear here</div>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            {jobs.map((j) => (
              <div key={j.id} style={{ display: "flex", flexDirection: "column", gap: 8, paddingBottom: 14, borderBottom: "1px solid var(--border-soft)" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span style={{ fontSize: 12.5, color: "var(--text-dim)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", maxWidth: 260 }}>
                    {j.request?.script || "Script"}
                  </span>
                  <StatusBadge status={j.status} />
                </div>

                {j.status === "completed" ? (
                  <>
                    <audio src={mediaUrl(j.output_url)} controls style={{ width: "100%" }} />
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 11.5, color: "var(--text-faint)" }}>
                      <span>{formatDuration(j.duration_seconds || 0)} · {j.request?.voice}</span>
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
