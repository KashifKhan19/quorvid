import { useEffect, useRef, useState } from "react";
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

function formatDuration(s) {
  const m = Math.floor(s / 60);
  const sec = Math.round(s % 60);
  return m > 0 ? `${m}m ${sec}s` : `${sec}s`;
}

export default function RepurposePage() {
  const [source, setSource] = useState("upload"); // "upload" | "library"
  const [uploading, setUploading] = useState(false);
  const [uploadInfo, setUploadInfo] = useState(null);
  const [trimSilenceGaps, setTrimSilenceGaps] = useState(false);
  const [libraryJobs, setLibraryJobs] = useState([]);
  const [selectedLibraryId, setSelectedLibraryId] = useState("");
  const [numShorts, setNumShorts] = useState(3);
  const quote = useQuote({ kind: "repurpose", num_shorts: numShorts });
  const [minDuration, setMinDuration] = useState(20);
  const [maxDuration, setMaxDuration] = useState(60);
  const [aspectRatio, setAspectRatio] = useState("9:16");
  const [captions, setCaptions] = useState(true);
  const [music, setMusic] = useState(false);
  const [musicStyle, setMusicStyle] = useState("auto");
  const [musicStyles, setMusicStyles] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [jobIds, setJobIds] = useState([]);
  const [doneIds, setDoneIds] = useState(() => new Set());
  const fileInputRef = useRef(null);
  const generating = jobIds.length > 0 && doneIds.size < jobIds.length;

  useEffect(() => {
    if (source === "library") {
      api.listVideos(100).then((jobs) => setLibraryJobs(jobs.filter((j) => j.status === "completed")));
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

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);

    const payload = {
      num_shorts: numShorts,
      min_duration: minDuration,
      max_duration: maxDuration,
      aspect_ratio: aspectRatio,
      captions,
      music,
      music_style: musicStyle,
    };
    if (source === "upload") {
      if (!uploadInfo) return setError("Upload a video first.");
      payload.source_upload_id = uploadInfo.upload_id;
    } else {
      if (!selectedLibraryId) return setError("Pick a video from your library.");
      payload.source_job_id = selectedLibraryId;
    }

    setSubmitting(true);
    try {
      const records = await api.createRepurposeBatch(payload);
      setDoneIds(new Set());
      setJobIds(records.map((r) => r.id));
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
            <h3 style={{ fontSize: 16, marginBottom: 4 }}>Repurpose a long video into Shorts</h3>
            <p style={{ fontSize: 13, color: "var(--text-faint)" }}>
              Upload a long-form video (or reuse one from your library) and it'll be transcribed,
              scanned for the most engaging moments, and cut into multiple standalone shorts —
              reframed, captioned, and ready to post.
            </p>
          </div>

          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button type="button" style={segBtn(source === "upload")} onClick={() => setSource("upload")}>
              <Icon name="upload" size={15} style={{ marginRight: 7, verticalAlign: "-3px" }} />Upload a video
            </button>
            <button type="button" style={segBtn(source === "library")} onClick={() => setSource("library")}>
              <Icon name="folder" size={15} style={{ marginRight: 7, verticalAlign: "-3px" }} />From my library
            </button>
          </div>

          {source === "upload" ? (
            <Field label="Video file" hint="MP4, MOV, MKV, WEBM, or AVI — up to 1GB.">
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: "var(--text-dim)", marginBottom: 8 }}>
                <input type="checkbox" checked={trimSilenceGaps} onChange={(e) => setTrimSilenceGaps(e.target.checked)} style={{ width: "auto" }} />
                Auto-trim dead air/silence before analyzing
              </label>
              <input ref={fileInputRef} type="file" accept="video/*" onChange={handleFileChange} />
              {uploading && <div style={{ fontSize: 12, color: "var(--text-faint)", marginTop: 6 }}>{trimSilenceGaps ? "Uploading and trimming silence..." : "Uploading..."}</div>}
              {uploadInfo && (
                <div style={{ fontSize: 12.5, color: "var(--success)", marginTop: 6 }}>
                  ✓ {uploadInfo.filename} — {formatDuration(uploadInfo.duration_seconds)}
                  {uploadInfo.original_duration_seconds && (
                    <span style={{ color: "var(--text-faint)" }}> (trimmed from {formatDuration(uploadInfo.original_duration_seconds)}, removed {formatDuration(uploadInfo.original_duration_seconds - uploadInfo.duration_seconds)} of silence)</span>
                  )}
                </div>
              )}
            </Field>
          ) : (
            <Field label="Source video">
              <select value={selectedLibraryId} onChange={(e) => setSelectedLibraryId(e.target.value)}>
                <option value="">Select a video...</option>
                {libraryJobs.map((j) => (
                  <option key={j.id} value={j.id}>
                    {(j.request?.title || j.request?.prompt || "Untitled").slice(0, 60)} — {formatDuration(j.duration_seconds || 0)}
                  </option>
                ))}
              </select>
              {libraryJobs.length === 0 && (
                <div style={{ fontSize: 11.5, color: "var(--text-faint)", marginTop: 6 }}>
                  No completed videos yet — generate one on the Create tab first, or upload a file instead.
                </div>
              )}
              {selectedLibraryId && libraryJobs.find((j) => j.id === selectedLibraryId)?.request?.captions && (
                <div style={{ fontSize: 11.5, color: "var(--warning)", marginTop: 6 }}>
                  ⚠ This video already has captions burned in — new captions will be skipped
                  automatically for these shorts to avoid overlapping double captions.
                </div>
              )}
            </Field>
          )}

          <div className="grid-3">
            <Field label={`Number of shorts: ${numShorts}`}>
              <input type="range" min={1} max={10} value={numShorts} onChange={(e) => setNumShorts(Number(e.target.value))} />
            </Field>
            <Field label={`Min length: ${minDuration}s`}>
              <input type="range" min={10} max={90} step={5} value={minDuration} onChange={(e) => setMinDuration(Number(e.target.value))} />
            </Field>
            <Field label={`Max length: ${maxDuration}s`}>
              <input type="range" min={15} max={180} step={5} value={maxDuration} onChange={(e) => setMaxDuration(Number(e.target.value))} />
            </Field>
          </div>

          <Field label="Aspect ratio">
            <AspectRatioPicker value={aspectRatio} onChange={setAspectRatio} />
          </Field>

          <div style={{ display: "flex", gap: 20 }}>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13.5, color: "var(--text-dim)" }}>
              <input type="checkbox" checked={captions} onChange={(e) => setCaptions(e.target.checked)} style={{ width: "auto" }} />
              Synced captions
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13.5, color: "var(--text-dim)" }}>
              <input type="checkbox" checked={music} onChange={(e) => setMusic(e.target.checked)} style={{ width: "auto" }} />
              Add background music
            </label>
          </div>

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
            {submitting
              ? "Analyzing & queuing..."
              : generating
              ? `Generating... (${doneIds.size}/${jobIds.length} done)`
              : `Find & generate ${numShorts} short${numShorts === 1 ? "" : "s"}`}
          </button>
          <QuoteHint quote={quote} showFree />
        </form>
      </Card>

      {jobIds.length > 0 && (
        <div>
          <h3 style={{ fontSize: 15, marginBottom: 12, color: "var(--text-dim)" }}>Shorts ({jobIds.length})</h3>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))", gap: 14 }}>
            {jobIds.map((id) => (
              <Card key={id} style={{ padding: 14 }}>
                <JobTracker jobId={id} compact onDone={() => setDoneIds((prev) => new Set(prev).add(id))} />
              </Card>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
