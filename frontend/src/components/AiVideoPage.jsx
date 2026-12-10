import { useEffect, useRef, useState } from "react";
import { api, mediaUrl } from "../api";
import Card from "./Card";
import Field from "./Field";
import Icon from "./Icon";
import GlyphBubble from "./GlyphBubble";
import StatusBadge from "./StatusBadge";
import CostHint from "./billing/CostHint";
import AspectRatioPicker, { AI_VIDEO_OPTIONS } from "./AspectRatioPicker";

const btnPrimary = {
  padding: "12px 20px", borderRadius: 10, border: "none", background: "var(--accent-gradient)", color: "#fff",
  fontWeight: 650, fontSize: 14.5, boxShadow: "0 6px 20px rgba(124,92,255,0.28)",
};

const seg = (active) => ({
  padding: "8px 14px", borderRadius: 9, fontSize: 13, fontWeight: 600, cursor: "pointer",
  border: active ? "1.5px solid var(--accent)" : "1px solid var(--border)",
  background: active ? "rgba(124,92,255,0.10)" : "var(--bg-elevated)",
  color: active ? "var(--text)" : "var(--text-dim)",
});

const EXAMPLES = [
  "A slow cinematic drone shot over a misty mountain lake at sunrise",
  "Macro shot of honey dripping from a wooden dipper, golden light",
  "An astronaut walking across the Moon's surface, Earth rising behind",
];

// Closest of the video shapes to an image's width/height, so "Animate" defaults to a shape that
// won't crop much of the picture.
function closestShape(width, height) {
  const target = width / height;
  let best = "16:9";
  let bestDiff = Infinity;
  for (const o of AI_VIDEO_OPTIONS) {
    const [w, h] = o.value.split(":").map(Number);
    const diff = Math.abs(Math.log(w / h) - Math.log(target));
    if (diff < bestDiff) {
      best = o.value;
      bestDiff = diff;
    }
  }
  return best;
}

export default function AiVideoPage({ startImage = null, onClearStartImage }) {
  const [options, setOptions] = useState(null);
  const [prompt, setPrompt] = useState(startImage ? "Subtle natural motion with a slow cinematic camera push-in" : "");
  const [fromImage, setFromImage] = useState(startImage); // an image made in the Image Generator
  const [aspect, setAspect] = useState("16:9");
  const [duration, setDuration] = useState(5);
  const [resolution, setResolution] = useState("480p");
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [jobs, setJobs] = useState([]);
  const timers = useRef({});

  useEffect(() => {
    api.aiVideoOptions().then(setOptions).catch(() => setOptions({ configured: false }));
    const t = timers.current;
    return () => Object.values(t).forEach(clearTimeout);
  }, []);

  useEffect(() => {
    if (!startImage) return undefined;
    let live = true;
    const img = new Image();
    img.onload = () => live && setAspect(closestShape(img.naturalWidth, img.naturalHeight));
    img.src = mediaUrl(startImage.url);
    return () => { live = false; };
  }, [startImage]);

  useEffect(() => {
    if (!file) return undefined;
    const url = URL.createObjectURL(file);
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function track(id) {
    async function poll() {
      try {
        const j = await api.getAiVideo(id);
        setJobs((prev) => prev.map((x) => (x.id === id ? j : x)));
        if (j.status === "completed" || j.status === "failed") return;
      } catch {
        // transient — keep polling
      }
      timers.current[id] = setTimeout(poll, 3000);
    }
    timers.current[id] = setTimeout(poll, 3000);
  }

  async function submit(e) {
    e.preventDefault();
    setError(null);
    if (prompt.trim().length < 3) return setError("Describe the video you want first.");
    setSubmitting(true);
    try {
      const record = await api.createAiVideo({
        prompt: prompt.trim(), aspectRatio: aspect, duration, resolution, file,
        imageId: !file && fromImage ? fromImage.id : undefined,
      });
      setJobs((prev) => [record, ...prev]);
      track(record.id);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  if (options && !options.configured) {
    return (
      <Card style={{ textAlign: "center", padding: 60, color: "var(--text-faint)" }}>
        <GlyphBubble name="video" style={{ marginBottom: 12 }} />
        <div style={{ fontSize: 15, fontWeight: 600, color: "var(--text)", marginBottom: 6 }}>AI video isn't available right now</div>
        <div style={{ fontSize: 13, maxWidth: 420, margin: "0 auto" }}>This feature is temporarily unavailable. Please check back soon.</div>
      </Card>
    );
  }

  const generating = jobs.some((j) => !["completed", "failed"].includes(j.status));
  const aspectOptions = AI_VIDEO_OPTIONS.filter((o) => !options || options.aspect_ratios.includes(o.value));

  return (
    <div className="split-layout">
      <Card>
        <form onSubmit={submit} style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <div>
            <h3 style={{ fontSize: 16, marginBottom: 4 }}>AI video clip</h3>
            <p style={{ fontSize: 13, color: "var(--text-faint)" }}>
              Describe a scene and get a short, realistic video clip — or upload a picture and bring it to life.
            </p>
          </div>

          <Field label="What should happen in the video?" hint="Describe the subject, the camera movement and the lighting.">
            <textarea
              rows={4} value={prompt} maxLength={1500} onChange={(e) => setPrompt(e.target.value)}
              placeholder="e.g. A slow cinematic drone shot over a misty mountain lake at sunrise"
            />
          </Field>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: -8 }}>
            {EXAMPLES.map((ex) => (
              <button key={ex} type="button" onClick={() => setPrompt(ex)} style={{ ...seg(false), fontSize: 12, padding: "5px 10px", fontWeight: 500 }}>
                {ex.length > 38 ? `${ex.slice(0, 36)}…` : ex}
              </button>
            ))}
          </div>

          <Field label="Start from a picture (optional)" hint="The video will animate your picture. It's cropped to the shape you choose below.">
            {fromImage && !file && (
              <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
                <img src={mediaUrl(fromImage.url)} alt="Image to animate" style={{ height: 64, borderRadius: 8, border: "1px solid var(--border)" }} />
                <div style={{ fontSize: 12.5, color: "var(--text-dim)", flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  Animating: {fromImage.label}
                </div>
                <button
                  type="button" style={{ ...seg(false), fontSize: 12, padding: "5px 10px" }}
                  onClick={() => { setFromImage(null); onClearStartImage?.(); }}
                >
                  Remove
                </button>
              </div>
            )}
            <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => setFile(e.target.files?.[0] || null)} />
            {preview && (
              <div style={{ display: "flex", alignItems: "center", gap: 10, marginTop: 8 }}>
                <img src={preview} alt="Start frame" style={{ height: 64, borderRadius: 8, border: "1px solid var(--border)" }} />
                <button type="button" style={{ ...seg(false), fontSize: 12, padding: "5px 10px" }} onClick={() => setFile(null)}>Remove</button>
              </div>
            )}
          </Field>

          <Field label="Shape">
            <AspectRatioPicker value={aspect} onChange={setAspect} options={aspectOptions} />
          </Field>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14 }}>
            <Field label="Length">
              <div style={{ display: "flex", gap: 8 }}>
                {(options?.durations || [5, 10]).map((d) => (
                  <button key={d} type="button" style={seg(duration === d)} onClick={() => setDuration(d)}>{d} seconds</button>
                ))}
              </div>
            </Field>
            <Field label="Quality">
              <div style={{ display: "flex", gap: 8 }}>
                <button type="button" style={seg(resolution === "480p")} onClick={() => setResolution("480p")}>Standard</button>
                <button type="button" style={seg(resolution === "720p")} onClick={() => setResolution("720p")}>HD</button>
              </div>
            </Field>
          </div>

          {error && <div style={{ color: "var(--danger)", fontSize: 13 }}>{error}</div>}

          <button type="submit" disabled={submitting || generating} style={{ ...btnPrimary, opacity: submitting || generating ? 0.7 : 1, alignSelf: "flex-start" }}>
            {submitting ? "Starting..." : generating ? "Generating video..." : "Generate video clip"}
          </button>
          <CostHint feature={resolution === "720p" ? "ai_video_hd" : "ai_video"} count={duration / 5} />
        </form>
      </Card>

      <Card style={{ position: "sticky", top: 20, minHeight: 300 }}>
        {jobs.length === 0 ? (
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", height: 260, gap: 10, color: "var(--text-faint)", textAlign: "center" }}>
            <GlyphBubble name="video" />
            <div style={{ fontSize: 13.5 }}>Your video clips will appear here</div>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            {jobs.map((j) => (
              <div key={j.id} style={{ display: "flex", flexDirection: "column", gap: 8, paddingBottom: 14, borderBottom: "1px solid var(--border-soft)" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <span style={{ fontSize: 12.5, color: "var(--text-dim)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {j.request?.prompt}
                  </span>
                  <StatusBadge status={j.status} />
                </div>
                {j.status === "completed" ? (
                  <>
                    <video src={mediaUrl(j.output_url)} controls loop playsInline style={{ width: "100%", maxHeight: 460, borderRadius: 8, background: "#000", display: "block" }} />
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 11.5, color: "var(--text-faint)" }}>
                      <span>{j.request?.aspect_ratio} · {j.request?.duration}s · {j.request?.resolution === "720p" ? "HD" : "Standard"}</span>
                      <a href={mediaUrl(j.output_url)} download style={{ color: "var(--accent)", fontWeight: 600, textDecoration: "none" }}>Download MP4 ↓</a>
                    </div>
                  </>
                ) : j.status === "failed" ? (
                  <div style={{ fontSize: 12.5, color: "var(--danger)" }}>
                    {j.error || "Something went wrong."} {j.request && "Your credits were returned."}
                  </div>
                ) : (
                  <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: "var(--text-faint)" }}>
                    <Icon name="clock" size={14} /> {j.message || "Queued..."}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
