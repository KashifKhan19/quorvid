import { useEffect, useState } from "react";
import { api } from "../api";
import Card from "./Card";
import Icon from "./Icon";
import QuoteHint, { useQuote } from "./billing/QuoteHint";
import Field from "./Field";
import AspectRatioPicker from "./AspectRatioPicker";
import JobTracker from "./JobTracker";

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

const segBtn = (active) => ({
  flex: 1,
  padding: "9px 12px",
  borderRadius: 9,
  border: active ? "1.5px solid var(--accent)" : "1px solid var(--border)",
  background: active ? "rgba(124,92,255,0.10)" : "var(--bg-elevated)",
  color: active ? "var(--text)" : "var(--text-dim)",
  fontSize: 13,
  fontWeight: 600,
});

const LANGUAGES = [
  { code: "es", name: "Spanish" }, { code: "fr", name: "French" }, { code: "de", name: "German" },
  { code: "it", name: "Italian" }, { code: "pt", name: "Portuguese" }, { code: "hi", name: "Hindi" },
  { code: "ur", name: "Urdu" }, { code: "ar", name: "Arabic" }, { code: "ja", name: "Japanese" },
  { code: "ko", name: "Korean" }, { code: "zh", name: "Chinese" }, { code: "ru", name: "Russian" },
  { code: "tr", name: "Turkish" }, { code: "nl", name: "Dutch" }, { code: "pl", name: "Polish" },
  { code: "id", name: "Indonesian" }, { code: "vi", name: "Vietnamese" }, { code: "bn", name: "Bengali" },
];

function formatDuration(s) {
  const m = Math.floor(s / 60);
  const sec = Math.round(s % 60);
  return m > 0 ? `${m}m ${sec}s` : `${sec}s`;
}

export default function TranslatePage() {
  const [source, setSource] = useState("library"); // "library" | "upload"
  const [libraryJobs, setLibraryJobs] = useState([]);
  const [sourceId, setSourceId] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadInfo, setUploadInfo] = useState(null);
  const [trimSilenceGaps, setTrimSilenceGaps] = useState(false);
  const [uploadAspectRatio, setUploadAspectRatio] = useState("9:16");
  const [languageCode, setLanguageCode] = useState("es");
  const [customCode, setCustomCode] = useState("");
  const [useCustom, setUseCustom] = useState(false);
  const [captions, setCaptions] = useState(true);
  const [voice, setVoice] = useState("auto"); // "auto" = premium voice when available, "standard" = free voice
  const [music, setMusic] = useState(false);
  const [musicStyle, setMusicStyle] = useState("auto");
  const [musicStyles, setMusicStyles] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [jobIds, setJobIds] = useState([]);
  const [activeJobId, setActiveJobId] = useState(null); // the most recently submitted job, until it finishes
  const generating = activeJobId !== null;

  useEffect(() => {
    if (source === "library") {
      api.listVideos(100).then((jobs) => setLibraryJobs(jobs.filter((j) => j.status === "completed" && j.segments?.length)));
    }
  }, [source]);

  useEffect(() => {
    api.musicStyles().then(setMusicStyles).catch(() => {});
  }, []);

  async function handleFileChange(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setUploading(true);
    setUploadInfo(null);
    try {
      const info = await api.uploadForRepurpose(file, undefined, trimSilenceGaps);
      setUploadInfo(info);
    } catch (e) {
      setError(e.message);
    } finally {
      setUploading(false);
    }
  }

  const quote = useQuote({
    kind: "translation", voice,
    source_job_id: source === "library" && sourceId ? sourceId : null,
    source_seconds: source === "upload" ? uploadInfo?.duration_seconds || null : null,
  });

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);

    const code = useCustom ? customCode.trim() : languageCode;
    const name = useCustom ? customCode.trim() : LANGUAGES.find((l) => l.code === languageCode)?.name;
    if (!code || !name) return setError("Enter a language code and name.");

    const payload = { target_language_code: code, target_language_name: name, voice, music, music_style: musicStyle };
    if (source === "library") {
      if (!sourceId) return setError("Pick a video to translate.");
      payload.source_job_id = sourceId;
    } else {
      if (!uploadInfo) return setError("Upload a video first.");
      payload.source_upload_id = uploadInfo.upload_id;
      payload.aspect_ratio = uploadAspectRatio;
      payload.captions = captions;
    }

    setSubmitting(true);
    try {
      const record = await api.translateVideo(payload);
      setJobIds((prev) => [record.id, ...prev]);
      setActiveJobId(record.id);
    } catch (e) {
      setError(e.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      <Card>
        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <div>
            <h3 style={{ fontSize: 16, marginBottom: 4 }}>Translate / dub a video</h3>
            <p style={{ fontSize: 13, color: "var(--text-faint)" }}>
              Translates the script, re-voices it in the target language, and retimes the visuals
              to the new speech length. Works on videos you've generated here, or any video you
              upload from your computer (transcribed automatically first).
            </p>
          </div>

          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button type="button" style={segBtn(source === "library")} onClick={() => setSource("library")}>
              <Icon name="folder" size={15} style={{ marginRight: 7, verticalAlign: "-3px" }} />From my library
            </button>
            <button type="button" style={segBtn(source === "upload")} onClick={() => setSource("upload")}>
              <Icon name="upload" size={15} style={{ marginRight: 7, verticalAlign: "-3px" }} />Upload from my computer
            </button>
          </div>

          {source === "library" ? (
            <Field label="Source video">
              <select value={sourceId} onChange={(e) => setSourceId(e.target.value)}>
                <option value="">Select a video...</option>
                {libraryJobs.map((j) => (
                  <option key={j.id} value={j.id}>
                    {(j.request?.title || j.request?.prompt || "Untitled").slice(0, 60)} — {formatDuration(j.duration_seconds || 0)}
                  </option>
                ))}
              </select>
              {libraryJobs.length === 0 && (
                <div style={{ fontSize: 11.5, color: "var(--text-faint)", marginTop: 6 }}>
                  No eligible videos yet — generate one on the Create tab first, or upload a file instead.
                </div>
              )}
            </Field>
          ) : (
            <>
              <Field label="Video file" hint="MP4, MOV, MKV, WEBM, or AVI — up to 1GB.">
                <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: "var(--text-dim)", marginBottom: 8 }}>
                  <input type="checkbox" checked={trimSilenceGaps} onChange={(e) => setTrimSilenceGaps(e.target.checked)} style={{ width: "auto" }} />
                  Auto-trim dead air/silence before translating
                </label>
                <input type="file" accept="video/*" onChange={handleFileChange} disabled={uploading} />
                {uploading && <div style={{ fontSize: 12, color: "var(--text-faint)", marginTop: 6 }}>{trimSilenceGaps ? "Uploading and trimming silence..." : "Uploading..."}</div>}
                {uploadInfo && (
                  <div style={{ fontSize: 12.5, color: "var(--success)", marginTop: 6 }}>
                    ✓ {uploadInfo.filename} — {formatDuration(uploadInfo.duration_seconds)}
                    {uploadInfo.original_duration_seconds && (
                      <span style={{ color: "var(--text-faint)" }}> (trimmed from {formatDuration(uploadInfo.original_duration_seconds)})</span>
                    )}
                  </div>
                )}
                <div style={{ fontSize: 11.5, color: "var(--warning)", marginTop: 6 }}>
                  ⚠ If this video already has burned-in captions/text of its own, the new
                  translated captions will overlap them — unlike videos made here, there's no way
                  to detect that automatically for an outside file.
                </div>
              </Field>
              <Field label="Output aspect ratio">
                <AspectRatioPicker value={uploadAspectRatio} onChange={setUploadAspectRatio} />
              </Field>
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13.5, color: "var(--text-dim)" }}>
                <input type="checkbox" checked={captions} onChange={(e) => setCaptions(e.target.checked)} style={{ width: "auto" }} />
                Synced captions
              </label>
            </>
          )}

          <Field label="Voice" hint="A standard voice costs about a third as much per minute as a premium voice.">
            <select value={voice} onChange={(e) => setVoice(e.target.value)}>
              <option value="auto">{quote?.lines?.[0]?.label?.startsWith("Premium") ? "Premium voice — auto-picked for the language" : "Auto (recommended)"}</option>
              <option value="standard">Standard voice — auto-picked, lower price</option>
            </select>
          </Field>

          <Field label="Target language">
            <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
              <select
                value={useCustom ? "__custom__" : languageCode}
                onChange={(e) => {
                  if (e.target.value === "__custom__") setUseCustom(true);
                  else { setUseCustom(false); setLanguageCode(e.target.value); }
                }}
                style={{ minWidth: 180 }}
              >
                {LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>{l.name}</option>
                ))}
                <option value="__custom__">Other (enter code)...</option>
              </select>
              {useCustom && (
                <input
                  type="text"
                  placeholder="e.g. 'sv' + 'Swedish'"
                  value={customCode}
                  onChange={(e) => setCustomCode(e.target.value)}
                  style={{ width: 200 }}
                />
              )}
            </div>
          </Field>

          <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13.5, color: "var(--text-dim)" }}>
            <input type="checkbox" checked={music} onChange={(e) => setMusic(e.target.checked)} style={{ width: "auto" }} />
            Add background music
          </label>

          {music && (
            <Field label="Music style" hint="100% generated, no-copyright by construction — mixed so vocals stay clear.">
              <select value={musicStyle} onChange={(e) => setMusicStyle(e.target.value)}>
                <option value="auto">Auto</option>
                {musicStyles.map((s) => (
                  <option key={s.key} value={s.key}>{s.label} — {s.mood}</option>
                ))}
              </select>
            </Field>
          )}

          {error && <div style={{ color: "var(--danger)", fontSize: 13 }}>{error}</div>}

          <button type="submit" disabled={submitting || uploading || generating} style={{ ...btnPrimary, opacity: submitting || generating ? 0.7 : 1, alignSelf: "flex-start" }}>
            {submitting ? "Starting..." : generating ? "Translating..." : "Translate video"}
          </button>
          <QuoteHint quote={quote} showFree />
        </form>
      </Card>

      {jobIds.length > 0 && (
        <div>
          <h3 style={{ fontSize: 15, marginBottom: 12, color: "var(--text-dim)" }}>Translations</h3>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))", gap: 14 }}>
            {jobIds.map((id) => (
              <Card key={id} style={{ padding: 14 }}>
                <JobTracker jobId={id} compact onDone={() => setActiveJobId((cur) => (cur === id ? null : cur))} />
              </Card>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
