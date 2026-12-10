import { useState } from "react";
import { api, mediaUrl, API_BASE } from "../api";
import Card from "./Card";
import Icon from "./Icon";
import GlyphBubble from "./GlyphBubble";
import CostHint from "./billing/CostHint";
import Field from "./Field";
import AspectRatioPicker, { IMAGE_OPTIONS } from "./AspectRatioPicker";
import StatusBadge from "./StatusBadge";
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

const STYLES = [
  { value: "photorealistic", label: "Photorealistic", emoji: "📷" },
  { value: "cinematic", label: "Cinematic", emoji: "🎬" },
  { value: "cartoon", label: "Cartoon", emoji: "🎨" },
  { value: "anime", label: "Anime", emoji: "🌸" },
  { value: "fantasy_art", label: "Fantasy Art", emoji: "🐉" },
  { value: "digital_painting", label: "Digital Painting", emoji: "🖌️" },
  { value: "watercolor", label: "Watercolor", emoji: "💧" },
  { value: "three_d_render", label: "3D Render", emoji: "🧊" },
  { value: "sketch", label: "Sketch", emoji: "✏️" },
  { value: "minimalist", label: "Minimalist", emoji: "◻️" },
];

const PROVIDER_LABEL = {
  ai: { text: "AI-generated", color: "var(--accent)" },
  tool: { text: "Enhanced image", color: "var(--accent)" },
  stock: { text: "Stock photo — a custom image couldn't be generated this time, so your style wasn't applied", color: "var(--text-faint)" },
  placeholder: { text: "Placeholder — we couldn't create this image. Please try again in a moment.", color: "var(--danger)" },
};

async function pollImageJob(id, onUpdate) {
  while (true) {
    const res = await fetch(`${API_BASE}/api/images/${id}`);
    if (!res.ok) throw new Error("Lost track of the image job.");
    const data = await res.json();
    onUpdate(data);
    if (data.status === "completed" || data.status === "failed") return data;
    await new Promise((r) => setTimeout(r, 1000));
  }
}

export default function ImagePage({ onAnimate }) {
  const [mode, setMode] = useState("single"); // "single" | "bulk"
  const [prompt, setPrompt] = useState("");
  const [bulkPrompts, setBulkPrompts] = useState("");
  const [style, setStyle] = useState("photorealistic");
  const [aspectRatio, setAspectRatio] = useState("1:1");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [jobs, setJobs] = useState([]); // most recent first, live-updated in place
  const [enhanceFile, setEnhanceFile] = useState(null);
  const [toolBusy, setToolBusy] = useState(null); // `${tool}:${imageId|"upload"}` while a tool call is running
  // Unlike single mode (at most one job in flight), a bulk batch has several jobs in
  // flight at once -- checking only jobs[0] would report "done" the moment the FIRST one
  // finished, re-enabling the button while the rest of the batch was still generating.
  const inFlight = jobs.filter((j) => !["completed", "failed"].includes(j.status));
  const generating = inFlight.length > 0;
  const bulkCount = mode === "bulk" ? parsePromptList(bulkPrompts).length : 0;

  function trackJob(record) {
    pollImageJob(record.id, (updated) => {
      setJobs((prev) => prev.map((j) => (j.id === updated.id ? updated : j)));
    }).catch((e) => {
      setJobs((prev) => prev.map((j) => (j.id === record.id ? { ...j, status: "failed", error: e.message } : j)));
    });
  }

  // Upscale / remove-background: finishes in a few seconds, so the finished record comes back
  // directly and is added to the results list (no polling needed).
  async function runTool(tool, { file, imageId }) {
    const key = `${tool}:${imageId || "upload"}`;
    setToolBusy(key);
    setError(null);
    try {
      const record = await api.imageTool(tool, { file, imageId });
      setJobs((prev) => [record, ...prev]);
      if (file) setEnhanceFile(null);
    } catch (e) {
      setError(e.message);
    } finally {
      setToolBusy(null);
    }
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);

    if (mode === "single") {
      if (!prompt.trim()) return setError("Describe the image you want first.");
      setSubmitting(true);
      try {
        const record = await api.generateImage({ prompt: prompt.trim(), style, aspect_ratio: aspectRatio });
        setJobs((prev) => [record, ...prev]);
        trackJob(record);
      } catch (e) {
        setError(e.message);
      } finally {
        setSubmitting(false);
      }
      return;
    }

    // Bulk mode
    const prompts = parsePromptList(bulkPrompts);
    if (prompts.length === 0) return setError("Add at least one prompt (one per line).");
    if (prompts.length > 50) return setError("Max 50 images per batch.");

    setSubmitting(true);
    try {
      const records = await api.generateImageBatch({
        items: prompts.map((p) => ({ prompt: p })),
        style,
        aspect_ratio: aspectRatio,
      });
      setJobs((prev) => [...records, ...prev]);
      records.forEach(trackJob);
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
            <h3 style={{ fontSize: 16, marginBottom: 4 }}>Image generator</h3>
            <p style={{ fontSize: 13, color: "var(--text-faint)" }}>
              Describe an image, pick a style and aspect ratio, and we'll create it for you.
            </p>
          </div>

          <div style={{ display: "flex", gap: 8 }}>
            <button
              type="button"
              onClick={() => setMode("single")}
              style={{
                padding: "8px 14px", borderRadius: 9, fontSize: 13, fontWeight: 600,
                border: mode === "single" ? "1.5px solid var(--accent)" : "1px solid var(--border)",
                background: mode === "single" ? "rgba(124,92,255,0.10)" : "var(--bg-elevated)",
                color: mode === "single" ? "var(--text)" : "var(--text-dim)",
              }}
            >
              <Icon name="image" size={15} style={{ marginRight: 7, verticalAlign: "-3px" }} />Single image
            </button>
            <button
              type="button"
              onClick={() => setMode("bulk")}
              style={{
                padding: "8px 14px", borderRadius: 9, fontSize: 13, fontWeight: 600,
                border: mode === "bulk" ? "1.5px solid var(--accent)" : "1px solid var(--border)",
                background: mode === "bulk" ? "rgba(124,92,255,0.10)" : "var(--bg-elevated)",
                color: mode === "bulk" ? "var(--text)" : "var(--text-dim)",
              }}
            >
              <Icon name="layers" size={15} style={{ marginRight: 7, verticalAlign: "-3px" }} />Mass produce
            </button>
          </div>

          {mode === "single" ? (
            <Field label="Prompt" hint="Be specific — subject, setting, action, mood.">
              <textarea
                rows={4}
                placeholder="e.g. 'a lighthouse on a rocky cliff at sunset, stormy waves crashing below'"
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
              />
            </Field>
          ) : (
            <Field
              label="Prompts — one per line"
              hint="Up to 50 images, one style + aspect ratio applied to all. Bullet points/numbering (-, *, •, 1.) are fine — stripped automatically."
            >
              <textarea
                rows={8}
                placeholder={"- a red mountain bike on a forest trail\n- a cup of hot tea on a wooden table\n- a lighthouse on a rocky cliff at sunset\n..."}
                value={bulkPrompts}
                onChange={(e) => setBulkPrompts(e.target.value)}
              />
            </Field>
          )}

          <Field label="Style">
            <div style={{ display: "flex", flexWrap: "wrap", gap: 7 }}>
              {STYLES.map((s) => (
                <button
                  key={s.value}
                  type="button"
                  onClick={() => setStyle(s.value)}
                  style={{
                    padding: "7px 13px",
                    borderRadius: 999,
                    fontSize: 12.5,
                    fontWeight: 600,
                    border: style === s.value ? "1.5px solid var(--accent)" : "1px solid var(--border)",
                    background: style === s.value ? "rgba(124,92,255,0.12)" : "var(--bg-elevated)",
                    color: style === s.value ? "var(--text)" : "var(--text-dim)",
                  }}
                >
                  {s.emoji} {s.label}
                </button>
              ))}
            </div>
          </Field>

          <Field label="Aspect ratio">
            <AspectRatioPicker value={aspectRatio} onChange={setAspectRatio} options={IMAGE_OPTIONS} />
          </Field>

          {error && <div style={{ color: "var(--danger)", fontSize: 13 }}>{error}</div>}

          <button type="submit" disabled={submitting || generating} style={{ ...btnPrimary, opacity: submitting || generating ? 0.7 : 1, alignSelf: "flex-start" }}>
            {submitting
              ? "Starting..."
              : generating
              ? mode === "bulk"
                ? `Generating... (${inFlight.length} left)`
                : "Generating image..."
              : mode === "bulk"
              ? `Generate ${bulkCount || ""} image${bulkCount === 1 ? "" : "s"}`
              : "Generate image"}
          </button>
          <CostHint feature="image" count={mode === "bulk" ? bulkCount : 1} />
        </form>

        <div style={{ marginTop: 22, paddingTop: 18, borderTop: "1px solid var(--border-soft)", display: "flex", flexDirection: "column", gap: 10 }}>
          <div>
            <h3 style={{ fontSize: 15, marginBottom: 2 }}>Enhance a photo</h3>
            <p style={{ fontSize: 12.5, color: "var(--text-faint)" }}>
              Upload any image to make it 4× sharper and larger, or cut out the subject on a transparent background.
            </p>
          </div>
          <input
            type="file" accept="image/png,image/jpeg,image/webp"
            onChange={(e) => setEnhanceFile(e.target.files?.[0] || null)}
          />
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button
              type="button" className="btn" disabled={!enhanceFile || !!toolBusy}
              onClick={() => runTool("upscale", { file: enhanceFile })}
            >
              {toolBusy === "upscale:upload" ? "Upscaling..." : "Upscale 4×"}
            </button>
            <button
              type="button" className="btn" disabled={!enhanceFile || !!toolBusy}
              onClick={() => runTool("remove-background", { file: enhanceFile })}
            >
              {toolBusy === "remove-background:upload" ? "Removing..." : "Remove background"}
            </button>
          </div>
          <div style={{ display: "flex", gap: 14, flexWrap: "wrap" }}>
            <CostHint feature="image_upscale" unit="to upscale" />
            <CostHint feature="image_remove_bg" unit="to remove a background" />
          </div>
        </div>
      </Card>

      <Card style={{ position: "sticky", top: 20, minHeight: 300 }}>
        {jobs.length === 0 ? (
          <div
            style={{
              display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center",
              height: 260, gap: 10, color: "var(--text-faint)", textAlign: "center",
            }}
          >
            <GlyphBubble name="image" />
            <div style={{ fontSize: 13.5 }}>Your generated images will appear here</div>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            {jobs.map((j) => (
              <div key={j.id} style={{ display: "flex", flexDirection: "column", gap: 8, paddingBottom: 14, borderBottom: "1px solid var(--border-soft)" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span style={{ fontSize: 12.5, color: "var(--text-dim)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", maxWidth: 260 }}>
                    {j.request?.prompt || "Image"}
                  </span>
                  <StatusBadge status={j.status} />
                </div>

                {j.status === "completed" ? (
                  <>
                    <img
                      src={mediaUrl(j.output_url)}
                      alt={j.request?.prompt || "Generated"}
                      style={{ width: "100%", borderRadius: 8, border: "1px solid var(--border)", display: "block" }}
                    />
                    <div style={{ fontSize: 11, color: PROVIDER_LABEL[j.provider]?.color || "var(--text-faint)" }}>
                      {PROVIDER_LABEL[j.provider]?.text || j.provider}
                    </div>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                      {onAnimate && (
                        <button
                          type="button" className="btn btn-primary" style={{ padding: "5px 10px", fontSize: 12 }}
                          onClick={() => onAnimate({ id: j.id, url: j.output_url, label: j.request?.prompt || "Image" })}
                        >
                          <Icon name="video" size={13} /> Animate
                        </button>
                      )}
                      <button
                        type="button" className="btn" style={{ padding: "5px 10px", fontSize: 12 }}
                        disabled={!!toolBusy} onClick={() => runTool("upscale", { imageId: j.id })}
                      >
                        {toolBusy === `upscale:${j.id}` ? "Upscaling..." : "Upscale 4×"}
                      </button>
                      <button
                        type="button" className="btn" style={{ padding: "5px 10px", fontSize: 12 }}
                        disabled={!!toolBusy} onClick={() => runTool("remove-background", { imageId: j.id })}
                      >
                        {toolBusy === `remove-background:${j.id}` ? "Removing..." : "Remove background"}
                      </button>
                    </div>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 11.5, color: "var(--text-faint)" }}>
                      <span>{[j.request?.style?.replace(/_/g, " "), j.request?.aspect_ratio].filter(Boolean).join(" · ")}</span>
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
