import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import Card from "./Card";
import Icon from "./Icon";
import GlyphBubble from "./GlyphBubble";
import CostHint from "./billing/CostHint";
import Field from "./Field";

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

export default function CloneVoicePage() {
  const [eligibility, setEligibility] = useState(null);
  const [voices, setVoices] = useState([]);
  const [loadingVoices, setLoadingVoices] = useState(true);
  const [name, setName] = useState("");
  const [files, setFiles] = useState([]);
  const [recording, setRecording] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const mediaRecorderRef = useRef(null);
  const chunksRef = useRef([]);
  const timerRef = useRef(null);

  function loadClonedVoices() {
    setLoadingVoices(true);
    api.clonedVoices().then(setVoices).catch(() => {}).finally(() => setLoadingVoices(false));
  }

  useEffect(() => {
    api.voiceCloningEligibility().then(setEligibility).catch(() => setEligibility({ configured: false }));
    loadClonedVoices();
  }, []);

  async function startRecording() {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = ["audio/webm", "audio/mp4", "audio/ogg"].find((t) => window.MediaRecorder?.isTypeSupported?.(t)) || "";
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      chunksRef.current = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
        const ext = (recorder.mimeType || "audio/webm").includes("mp4") ? "m4a" : (recorder.mimeType || "").includes("ogg") ? "ogg" : "webm";
        const file = new File([blob], `recording-${Date.now()}.${ext}`, { type: blob.type });
        setFiles((prev) => [...prev, file]);
        stream.getTracks().forEach((t) => t.stop());
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setRecording(true);
      setRecordSeconds(0);
      timerRef.current = setInterval(() => setRecordSeconds((s) => s + 1), 1000);
    } catch (e) {
      setError("Couldn't access your microphone — check browser permissions.");
    }
  }

  function stopRecording() {
    mediaRecorderRef.current?.stop();
    clearInterval(timerRef.current);
    setRecording(false);
  }

  function removeFile(idx) {
    setFiles((prev) => prev.filter((_, i) => i !== idx));
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    if (!name.trim()) return setError("Give this voice a name.");
    if (files.length === 0) return setError("Add at least one audio sample (clean speech, ideally 1+ minute total) by uploading or recording.");

    setSubmitting(true);
    try {
      const result = await api.cloneVoice(name.trim(), files);
      setSuccess(`"${result.name}" cloned successfully — it's now available in the Voice picker.`);
      setName("");
      setFiles([]);
      loadClonedVoices();
    } catch (e) {
      setError(e.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete(voiceId) {
    setDeletingId(voiceId);
    try {
      await api.deleteClonedVoice(voiceId);
      loadClonedVoices();
    } catch (e) {
      setError(e.message);
    } finally {
      setDeletingId(null);
    }
  }

  if (!eligibility) return <div style={{ color: "var(--text-faint)" }}>Checking voice cloning availability...</div>;

  if (!eligibility.configured) {
    return (
      <Card style={{ textAlign: "center", padding: 60, color: "var(--text-faint)" }}>
        <GlyphBubble name="mic" style={{ marginBottom: 12 }} />
        <div style={{ fontSize: 15, fontWeight: 600, color: "var(--text)", marginBottom: 6 }}>Voice cloning isn't available right now</div>
        <div style={{ fontSize: 13, maxWidth: 420, margin: "0 auto" }}>
          This feature is temporarily unavailable. Please check back soon.
        </div>
      </Card>
    );
  }

  if (eligibility.can_clone === false) {
    return (
      <Card style={{ textAlign: "center", padding: 60, color: "var(--text-faint)" }}>
        <GlyphBubble name="mic" style={{ marginBottom: 12 }} />
        <div style={{ fontSize: 15, fontWeight: 600, color: "var(--text)", marginBottom: 6 }}>
          Voice cloning isn't available right now
        </div>
        <div style={{ fontSize: 13, maxWidth: 420, margin: "0 auto" }}>
          This feature is temporarily unavailable. Please check back soon.
        </div>
      </Card>
    );
  }

  return (
    <div className="split-layout-narrow">
      <Card>
        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <div>
            <h3 style={{ fontSize: 16, marginBottom: 4 }}>Clone a voice</h3>
            <p style={{ fontSize: 13, color: "var(--text-faint)" }}>
              Upload clean audio samples of a voice (ideally 1+ minute total, clear speech, minimal background
              noise) — or record directly below — and get back a voice you can pick anywhere the app asks for a
              voice.
            </p>
          </div>

          <Field label="Voice name">
            <input type="text" placeholder="e.g. 'My narration voice'" value={name} onChange={(e) => setName(e.target.value)} />
          </Field>

          <Field label="Record a sample" hint="Speak naturally for at least 30-60 seconds.">
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              {!recording ? (
                <button type="button" onClick={startRecording} style={{ ...btnPrimary, padding: "9px 16px", fontSize: 13 }}>
                  <Icon name="mic" size={15} style={{ marginRight: 7, verticalAlign: "-3px" }} />Record now
                </button>
              ) : (
                <button
                  type="button"
                  onClick={stopRecording}
                  style={{ padding: "9px 16px", borderRadius: 10, border: "none", background: "var(--danger)", color: "#fff", fontWeight: 650, fontSize: 13 }}
                >
                  ⏹ Stop ({recordSeconds}s)
                </button>
              )}
              {recording && (
                <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: "var(--danger)" }}>
                  <span style={{ width: 8, height: 8, borderRadius: "50%", background: "var(--danger)" }} />
                  Recording...
                </span>
              )}
            </div>
          </Field>

          <Field label="Or upload audio files" hint="Up to 25 files total. MP3/WAV, clean single-speaker speech.">
            <input
              type="file"
              accept="audio/*"
              multiple
              onChange={(e) => setFiles((prev) => [...prev, ...Array.from(e.target.files || [])])}
            />
          </Field>

          {files.length > 0 && (
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              {files.map((f, i) => (
                <div key={i} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 12, color: "var(--text-dim)", background: "var(--bg-elevated)", padding: "6px 10px", borderRadius: 6 }}>
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{f.name}</span>
                  <button type="button" onClick={() => removeFile(i)} style={{ border: "none", background: "none", color: "var(--danger)", cursor: "pointer", flexShrink: 0, marginLeft: 8 }}>
                    ×
                  </button>
                </div>
              ))}
            </div>
          )}

          {error && <div style={{ color: "var(--danger)", fontSize: 13 }}>{error}</div>}
          {success && <div style={{ color: "var(--accent)", fontSize: 13 }}>{success}</div>}

          <button type="submit" disabled={submitting} style={{ ...btnPrimary, opacity: submitting ? 0.7 : 1, alignSelf: "flex-start" }}>
            {submitting ? "Cloning voice..." : "Clone voice"}
          </button>
          <CostHint feature="voice_clone" unit="(one-time)" />
        </form>
      </Card>

      <Card style={{ position: "sticky", top: 20 }}>
        <h3 style={{ fontSize: 14, marginBottom: 4 }}>
          Your cloned voices {eligibility.voice_limit != null && `(${voices.length}/${eligibility.voice_limit} slots used)`}
        </h3>
        {loadingVoices ? (
          <div style={{ fontSize: 12.5, color: "var(--text-faint)" }}>Loading...</div>
        ) : voices.length === 0 ? (
          <div style={{ fontSize: 12.5, color: "var(--text-faint)" }}>No cloned voices yet.</div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 10, marginTop: 10 }}>
            {voices.map((v) => (
              <div
                key={v.voice_id}
                style={{
                  display: "flex", justifyContent: "space-between", alignItems: "center",
                  padding: "8px 10px", borderRadius: 8, border: "1px solid var(--border)",
                }}
              >
                <div style={{ fontSize: 13, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{v.name}</div>
                <button
                  type="button"
                  onClick={() => handleDelete(v.voice_id)}
                  disabled={deletingId === v.voice_id}
                  style={{ border: "none", background: "none", color: "var(--danger)", fontSize: 12, cursor: "pointer", flexShrink: 0 }}
                >
                  {deletingId === v.voice_id ? "..." : "Remove"}
                </button>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
