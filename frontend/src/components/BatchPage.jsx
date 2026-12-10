import { useEffect, useState } from "react";
import { api } from "../api";
import Card from "./Card";
import QuoteHint, { useQuote } from "./billing/QuoteHint";
import Field from "./Field";
import AspectRatioPicker from "./AspectRatioPicker";
import JobTracker from "./JobTracker";
import { parsePromptList } from "../utils/bulletList";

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

const VIDEO_TYPES = [
  { value: "explainer", label: "Explainer" },
  { value: "history", label: "History" },
  { value: "story", label: "Story" },
  { value: "motivational", label: "Motivational" },
  { value: "listicle", label: "Listicle" },
  { value: "news", label: "News" },
  { value: "cartoon", label: "Cartoon" },
  { value: "movie_explainer", label: "Movie Explainer" },
  { value: "game_lore", label: "Game Lore" },
  { value: "custom", label: "Custom" },
];

export default function BatchPage() {
  const [mode, setMode] = useState("prompt");
  const [rawItems, setRawItems] = useState("");
  const [videoType, setVideoType] = useState("listicle");
  const [aspectRatio, setAspectRatio] = useState("9:16");
  const [duration, setDuration] = useState(35);
  const [captions, setCaptions] = useState(true);
  const [music, setMusic] = useState(true);
  const [musicStyle, setMusicStyle] = useState("auto");
  const [musicStyles, setMusicStyles] = useState([]);
  const [template, setTemplate] = useState("classic");
  const [voice, setVoice] = useState("auto"); // "auto" = premium voice, "standard" = free voice
  const [narrationQuality, setNarrationQuality] = useState("best");
  const [templates, setTemplates] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [jobIds, setJobIds] = useState([]);
  const [doneIds, setDoneIds] = useState(() => new Set());
  const [batchId, setBatchId] = useState(null);
  const generating = jobIds.length > 0 && doneIds.size < jobIds.length;

  useEffect(() => {
    api.musicStylesWithAi().then(setMusicStyles).catch(() => {});
    api.templates().then(setTemplates).catch(() => {});
  }, []);

  function parseItems() {
    if (mode === "prompt") {
      return parsePromptList(rawItems).map((prompt) => ({ prompt }));
    }
    return rawItems
      .split(/\n-{3,}\n/)
      .map((s) => s.trim())
      .filter(Boolean)
      .map((script) => ({ script }));
  }

  const batchItems = parseItems();
  const quote = useQuote({
    kind: "video", mode, voice, narration_quality: narrationQuality, video_type: videoType, music, music_style: musicStyle,
    target_duration_seconds: mode === "script" ? 60 : duration,
    items: batchItems.slice(0, 50).map((item) => ({ script: mode === "script" ? item.script : null })),
  });

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    const items = parseItems();
    if (items.length === 0) return setError(mode === "prompt" ? "Add at least one topic (one per line)." : "Add at least one script (separate with a line of ---).");
    if (items.length > 50) return setError("Max 50 videos per batch.");

    setSubmitting(true);
    try {
      const records = await api.createBatch({
        items,
        mode,
        video_type: videoType,
        aspect_ratio: aspectRatio,
        target_duration_seconds: duration,
        voice,
        narration_quality: narrationQuality,
        visual_source: "auto",
        captions,
        music,
        music_style: musicStyle,
        template,
      });
      setDoneIds(new Set());
      setJobIds(records.map((r) => r.id));
      setBatchId(records[0]?.batch_id || null);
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
            <h3 style={{ fontSize: 16, marginBottom: 4 }}>Mass produce</h3>
            <p style={{ fontSize: 13, color: "var(--text-faint)" }}>
              Queue up a whole batch of Shorts/videos at once from a list of topics or scripts — great for
              churning out a week's worth of content in one go.
            </p>
          </div>

          <div style={{ display: "flex", gap: 8 }}>
            <button
              type="button"
              onClick={() => setMode("prompt")}
              style={{
                padding: "8px 14px", borderRadius: 9, fontSize: 13, fontWeight: 600,
                border: mode === "prompt" ? "1.5px solid var(--accent)" : "1px solid var(--border)",
                background: mode === "prompt" ? "rgba(124,92,255,0.10)" : "var(--bg-elevated)",
                color: mode === "prompt" ? "var(--text)" : "var(--text-dim)",
              }}
            >
              List of topics
            </button>
            <button
              type="button"
              onClick={() => setMode("script")}
              style={{
                padding: "8px 14px", borderRadius: 9, fontSize: 13, fontWeight: 600,
                border: mode === "script" ? "1.5px solid var(--accent)" : "1px solid var(--border)",
                background: mode === "script" ? "rgba(124,92,255,0.10)" : "var(--bg-elevated)",
                color: mode === "script" ? "var(--text)" : "var(--text-dim)",
              }}
            >
              List of scripts
            </button>
          </div>

          <Field
            label={mode === "prompt" ? "Topics — one per line" : "Scripts — separate each with a line of ---"}
            hint={
              mode === "prompt"
                ? "Up to 50 topics. Each becomes its own video. Bullet points/numbering (-, *, •, 1.) are fine — stripped automatically."
                : "Up to 50 scripts."
            }
          >
            <textarea
              rows={8}
              value={rawItems}
              onChange={(e) => setRawItems(e.target.value)}
              placeholder={
                mode === "prompt"
                  ? "- 5 mistakes new investors make\n- Why octopuses have three hearts\n- The true story of the Wright brothers\n..."
                  : "First video's script here.\n\n---\n\nSecond video's script here."
              }
            />
          </Field>

          <Field label="Video type — applied to all">
            <div style={{ display: "flex", flexWrap: "wrap", gap: 7 }}>
              {VIDEO_TYPES.map((t) => (
                <button
                  key={t.value}
                  type="button"
                  onClick={() => setVideoType(t.value)}
                  style={{
                    padding: "7px 13px", borderRadius: 999, fontSize: 12.5, fontWeight: 600,
                    border: videoType === t.value ? "1.5px solid var(--accent)" : "1px solid var(--border)",
                    background: videoType === t.value ? "rgba(124,92,255,0.12)" : "var(--bg-elevated)",
                    color: videoType === t.value ? "var(--text)" : "var(--text-dim)",
                  }}
                >
                  {t.label}
                </button>
              ))}
            </div>
          </Field>

          <Field label="Aspect ratio — applied to all">
            <AspectRatioPicker value={aspectRatio} onChange={setAspectRatio} />
          </Field>

          {mode === "prompt" && (
            <Field label={`Target length: ~${duration}s each`}>
              <input type="range" min={15} max={180} step={5} value={duration} onChange={(e) => setDuration(Number(e.target.value))} />
            </Field>
          )}

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14 }}>
            <Field label="Voice — applied to all" hint="Standard voices are free; a premium voice uses credits per minute of narration.">
              <select value={voice} onChange={(e) => setVoice(e.target.value)}>
                <option value="auto">{quote?.premium_voice ? "Premium voice — auto-picked" : "Auto (recommended)"}</option>
                <option value="standard">Standard voice — free, auto-picked</option>
              </select>
            </Field>
            {quote?.premium_voice && voice === "auto" && (
              <Field label="Voice quality" hint="Fast costs about half as many credits per minute.">
                <select value={narrationQuality} onChange={(e) => setNarrationQuality(e.target.value)}>
                  <option value="best">Best quality</option>
                  <option value="fast">Fast</option>
                </select>
              </Field>
            )}
          </div>

          <div style={{ display: "flex", gap: 20 }}>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13.5, color: "var(--text-dim)" }}>
              <input type="checkbox" checked={captions} onChange={(e) => setCaptions(e.target.checked)} style={{ width: "auto" }} />
              Synced captions
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13.5, color: "var(--text-dim)" }}>
              <input type="checkbox" checked={music} onChange={(e) => setMusic(e.target.checked)} style={{ width: "auto" }} />
              Background music
            </label>
          </div>

          {music && (
            <Field label="Music style" hint="100% generated, no-copyright by construction — mixed so vocals stay clear.">
              <select value={musicStyle} onChange={(e) => setMusicStyle(e.target.value)}>
                <option value="auto">Auto (matches video type)</option>
                {musicStyles.map((s) => (
                  <option key={s.key} value={s.key}>{s.label} — {s.mood}</option>
                ))}
              </select>
            </Field>
          )}

          <Field label="Video template" hint="Transition style + pan/zoom intensity, applied to every video in the batch.">
            <select value={template} onChange={(e) => setTemplate(e.target.value)}>
              {templates.map((tpl) => (
                <option key={tpl.key} value={tpl.key}>{tpl.label} — {tpl.description}</option>
              ))}
            </select>
          </Field>

          {error && <div style={{ color: "var(--danger)", fontSize: 13 }}>{error}</div>}

          <button type="submit" disabled={submitting || generating} style={{ ...btnPrimary, opacity: submitting || generating ? 0.7 : 1, alignSelf: "flex-start" }}>
            {submitting
              ? "Queuing..."
              : generating
              ? `Generating... (${doneIds.size}/${jobIds.length} done)`
              : `Generate ${parseItems().length || ""} video${parseItems().length === 1 ? "" : "s"}`}
          </button>
          <QuoteHint quote={quote} showFree />
        </form>
      </Card>

      {jobIds.length > 0 && (
        <div>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
            <h3 style={{ fontSize: 15, color: "var(--text-dim)", margin: 0 }}>Batch progress ({jobIds.length})</h3>
            {batchId && doneIds.size > 0 && (
              <a
                href={api.batchZipUrl(batchId)} download
                style={{ display: "inline-flex", alignItems: "center", gap: 6, padding: "7px 14px", borderRadius: 9, fontSize: 12.5, fontWeight: 700, color: "var(--accent)", border: "1px solid var(--accent)", textDecoration: "none" }}
              >
                Download {doneIds.size < jobIds.length ? `${doneIds.size} finished so far` : "all"} as ZIP
              </a>
            )}
          </div>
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
