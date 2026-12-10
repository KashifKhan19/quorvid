import { useEffect, useState } from "react";
import { api, mediaUrl } from "../api";
import Card from "./Card";
import Icon from "./Icon";
import GlyphBubble from "./GlyphBubble";
import CostHint from "./billing/CostHint";
import QuoteHint, { useQuote } from "./billing/QuoteHint";
import { useMediaDuration } from "./billing/useMediaDuration";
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

const MODES = [
  { key: "sfx", icon: "volume", label: "Sound effects" },
  { key: "noise", icon: "brush", label: "Remove noise" },
  { key: "changer", icon: "repeat", label: "Voice changer" },
];

async function pollJob(getFn, id, onUpdate) {
  while (true) {
    const data = await getFn(id);
    onUpdate(data);
    if (data.status === "completed" || data.status === "failed") return data;
    await new Promise((r) => setTimeout(r, 1200));
  }
}

function ResultCard({ job, label }) {
  return (
    <div key={job.id} style={{ display: "flex", flexDirection: "column", gap: 8, paddingBottom: 14, borderBottom: "1px solid var(--border-soft)" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <span style={{ fontSize: 12.5, color: "var(--text-dim)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", maxWidth: 260 }}>
          {label}
        </span>
        <StatusBadge status={job.status} />
      </div>
      {job.status === "completed" ? (
        <>
          <audio src={mediaUrl(job.output_url)} controls style={{ width: "100%" }} />
          <a href={mediaUrl(job.output_url)} download style={{ alignSelf: "flex-end", color: "var(--accent)", fontWeight: 600, fontSize: 11.5, textDecoration: "none" }}>
            Download ↓
          </a>
        </>
      ) : job.status === "failed" ? (
        <div style={{ fontSize: 12.5, color: "var(--danger)" }}>{job.error || "Something went wrong."}</div>
      ) : (
        <div style={{ fontSize: 12, color: "var(--text-faint)" }}>{job.message || "Queued..."}</div>
      )}
    </div>
  );
}

export default function AudioToolsPage() {
  const [mode, setMode] = useState("sfx");
  const [disabled, setDisabled] = useState([]); // features switched off for this deployment

  const [configured, setConfigured] = useState(true);
  const [voices, setVoices] = useState([]);
  const [clonedVoices, setClonedVoices] = useState([]);

  // Sound effects
  const [sfxText, setSfxText] = useState("");
  const [sfxDuration, setSfxDuration] = useState("");

  // Noise removal
  const [noiseFile, setNoiseFile] = useState(null);

  // Voice changer
  const [changerFile, setChangerFile] = useState(null);
  const [changerVoiceId, setChangerVoiceId] = useState("");
  // These two are billed per minute of audio, so the price needs the picked file's length.
  const noiseSeconds = useMediaDuration(noiseFile);
  const changerSeconds = useMediaDuration(changerFile);
  const noiseQuote = useQuote({ kind: "noise_removal", source_seconds: noiseSeconds });
  const changerQuote = useQuote({ kind: "voice_changer", source_seconds: changerSeconds });

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [jobs, setJobs] = useState([]); // {id, label, ...jobFields}, most recent first

  useEffect(() => {
    api.capabilities().then((c) => setDisabled(c.disabled_features || [])).catch(() => {});
  }, []);

  useEffect(() => {
    api.voiceCloningEligibility().then((e) => setConfigured(!!e.configured)).catch(() => setConfigured(false));
    api.libraryVoices().then(setVoices).catch(() => {});
    api.clonedVoices().then(setClonedVoices).catch(() => {});
  }, []);

  const allVoices = [...voices, ...clonedVoices];

  function upsertJob(id, patch) {
    setJobs((prev) => prev.map((j) => (j.id === id ? { ...j, ...patch } : j)));
  }

  async function handleSfxSubmit(e) {
    e.preventDefault();
    setError(null);
    if (!sfxText.trim()) return setError("Describe the sound you want.");
    setSubmitting(true);
    try {
      const record = await api.generateSoundEffect({
        text: sfxText.trim(),
        duration_seconds: sfxDuration ? Number(sfxDuration) : undefined,
      });
      const label = sfxText.trim();
      setJobs((prev) => [{ ...record, label }, ...prev]);
      pollJob(api.getSoundEffect, record.id, (data) => upsertJob(record.id, data)).catch((e) =>
        upsertJob(record.id, { status: "failed", error: e.message })
      );
      setSfxText("");
    } catch (e) {
      setError(e.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleNoiseSubmit(e) {
    e.preventDefault();
    setError(null);
    if (!noiseFile) return setError("Choose an audio file first.");
    setSubmitting(true);
    try {
      const record = await api.isolateAudio(noiseFile);
      const label = noiseFile.name;
      setJobs((prev) => [{ ...record, label }, ...prev]);
      pollJob(api.getIsolateJob, record.id, (data) => upsertJob(record.id, data)).catch((e) =>
        upsertJob(record.id, { status: "failed", error: e.message })
      );
      setNoiseFile(null);
    } catch (e) {
      setError(e.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleChangerSubmit(e) {
    e.preventDefault();
    setError(null);
    if (!changerFile) return setError("Choose an audio file first.");
    if (!changerVoiceId) return setError("Pick a target voice.");
    setSubmitting(true);
    try {
      const record = await api.changeVoice(changerVoiceId, changerFile);
      const voiceName = allVoices.find((v) => v.voice_id === changerVoiceId)?.name || "new voice";
      const label = `${changerFile.name} → ${voiceName}`;
      setJobs((prev) => [{ ...record, label }, ...prev]);
      pollJob(api.getVoiceChangerJob, record.id, (data) => upsertJob(record.id, data)).catch((e) =>
        upsertJob(record.id, { status: "failed", error: e.message })
      );
      setChangerFile(null);
    } catch (e) {
      setError(e.message);
    } finally {
      setSubmitting(false);
    }
  }

  if (!configured) {
    return (
      <Card style={{ textAlign: "center", padding: 60, color: "var(--text-faint)" }}>
        <GlyphBubble name="sliders" style={{ marginBottom: 12 }} />
        <div style={{ fontSize: 15, fontWeight: 600, color: "var(--text)", marginBottom: 6 }}>Audio tools aren't available right now</div>
        <div style={{ fontSize: 13, maxWidth: 420, margin: "0 auto" }}>
          These tools are temporarily unavailable. Please check back soon.
        </div>
      </Card>
    );
  }

  return (
    <div className="split-layout">
      <Card>
        <div style={{ display: "flex", gap: 8, marginBottom: 18 }}>
          {MODES.filter((m) => !(m.key === "changer" && disabled.includes("voice_changer"))).map((m) => (
            <button
              key={m.key}
              type="button"
              onClick={() => setMode(m.key)}
              style={{
                padding: "8px 14px", borderRadius: 9, fontSize: 13, fontWeight: 600,
                border: mode === m.key ? "1.5px solid var(--accent)" : "1px solid var(--border)",
                background: mode === m.key ? "rgba(124,92,255,0.10)" : "var(--bg-elevated)",
                color: mode === m.key ? "var(--text)" : "var(--text-dim)",
              }}
            >
              <Icon name={m.icon} size={15} style={{ marginRight: 7, verticalAlign: "-3px" }} />{m.label}
            </button>
          ))}
        </div>

        {mode === "sfx" && (
          <form onSubmit={handleSfxSubmit} style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <p style={{ fontSize: 13, color: "var(--text-faint)" }}>
              Describe a sound (not speech) and get back a short audio clip — useful as a standalone
              effect or layered into a video scene alongside narration/music.
            </p>
            <Field label="Sound description">
              <input
                type="text"
                placeholder="e.g. 'glass shattering' or 'footsteps on gravel'"
                value={sfxText}
                onChange={(e) => setSfxText(e.target.value)}
              />
            </Field>
            <Field label="Duration (optional)" hint="0.5–22 seconds. Leave blank to let it pick a natural length.">
              <input type="number" min="0.5" max="22" step="0.5" placeholder="auto" value={sfxDuration} onChange={(e) => setSfxDuration(e.target.value)} />
            </Field>
            {error && <div style={{ color: "var(--danger)", fontSize: 13 }}>{error}</div>}
            <button type="submit" disabled={submitting} style={{ ...btnPrimary, opacity: submitting ? 0.7 : 1, alignSelf: "flex-start" }}>
              {submitting ? "Generating..." : "Generate sound"}
            </button>
            <CostHint feature="sound_effect" />
          </form>
        )}

        {mode === "noise" && (
          <form onSubmit={handleNoiseSubmit} style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <p style={{ fontSize: 13, color: "var(--text-faint)" }}>
              Upload a noisy recording (room echo, background hum, hiss) and get back a cleaned
              version with the voice isolated — useful before using a recording as a voice-clone
              sample, or narration source.
            </p>
            <Field label="Audio or video file">
              <input type="file" accept="audio/*,video/*" onChange={(e) => setNoiseFile(e.target.files?.[0] || null)} />
            </Field>
            {error && <div style={{ color: "var(--danger)", fontSize: 13 }}>{error}</div>}
            <button type="submit" disabled={submitting} style={{ ...btnPrimary, opacity: submitting ? 0.7 : 1, alignSelf: "flex-start" }}>
              {submitting ? "Processing..." : "Remove noise"}
            </button>
            {noiseFile && noiseSeconds ? <QuoteHint quote={noiseQuote} /> : <CostHint feature="noise_removal" unit="per minute of audio" />}
          </form>
        )}

        {mode === "changer" && (
          <form onSubmit={handleChangerSubmit} style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <p style={{ fontSize: 13, color: "var(--text-faint)" }}>
              Upload an existing recording and re-voice it in a different voice while keeping the
              original delivery and timing — different from cloning, which needs a written script
              instead of an existing performance.
            </p>
            <Field label="Audio file">
              <input type="file" accept="audio/*" onChange={(e) => setChangerFile(e.target.files?.[0] || null)} />
            </Field>
            <Field label="Target voice">
              <select value={changerVoiceId} onChange={(e) => setChangerVoiceId(e.target.value)}>
                <option value="">Choose a voice...</option>
                {voices.length > 0 && (
                  <optgroup label="Voice library">
                    {voices.map((v) => (
                      <option key={v.voice_id} value={v.voice_id}>{v.name}</option>
                    ))}
                  </optgroup>
                )}
                {clonedVoices.length > 0 && (
                  <optgroup label="My cloned voices">
                    {clonedVoices.map((v) => (
                      <option key={v.voice_id} value={v.voice_id}>🎙️ {v.name}</option>
                    ))}
                  </optgroup>
                )}
              </select>
            </Field>
            {error && <div style={{ color: "var(--danger)", fontSize: 13 }}>{error}</div>}
            <button type="submit" disabled={submitting} style={{ ...btnPrimary, opacity: submitting ? 0.7 : 1, alignSelf: "flex-start" }}>
              {submitting ? "Converting..." : "Convert voice"}
            </button>
            {changerFile && changerSeconds ? <QuoteHint quote={changerQuote} /> : <CostHint feature="voice_changer" unit="per minute of audio" />}
          </form>
        )}
      </Card>

      <Card style={{ position: "sticky", top: 20, minHeight: 300 }}>
        {jobs.length === 0 ? (
          <div
            style={{
              display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center",
              height: 260, gap: 10, color: "var(--text-faint)", textAlign: "center",
            }}
          >
            <GlyphBubble name="sliders" />
            <div style={{ fontSize: 13.5 }}>Your results will appear here</div>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            {jobs.map((j) => (
              <ResultCard key={j.id} job={j} label={j.label} />
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
