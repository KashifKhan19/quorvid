import { useEffect, useState } from "react";
import { api, mediaUrl } from "../api";
import Card from "./Card";
import GlyphBubble from "./GlyphBubble";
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

const btnGhost = {
  padding: "6px 10px",
  borderRadius: 7,
  border: "1px solid var(--border)",
  background: "var(--bg-elevated)",
  color: "var(--text-dim)",
  fontSize: 12,
  fontWeight: 600,
};

export default function SlideshowPage() {
  const quote = useQuote({ kind: "slideshow" });
  const [title, setTitle] = useState("");
  const [photos, setPhotos] = useState([]); // {asset_id, filename, url, caption}
  const [uploading, setUploading] = useState(false);
  const [aspectRatio, setAspectRatio] = useState("9:16");
  const [template, setTemplate] = useState("smooth");
  const [templates, setTemplates] = useState([]);
  const [music, setMusic] = useState(true);
  const [musicStyle, setMusicStyle] = useState("auto");
  const [musicStyles, setMusicStyles] = useState([]);
  const [captions, setCaptions] = useState(true);
  const [captionStyle, setCaptionStyle] = useState("bold");
  const [captionStyles, setCaptionStyles] = useState([]);
  const [brandKitId, setBrandKitId] = useState("");
  const [brandKits, setBrandKits] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState(null);
  const [jobId, setJobId] = useState(null);

  useEffect(() => {
    api.templates().then(setTemplates).catch(() => {});
    api.musicStyles().then(setMusicStyles).catch(() => {});
    api.captionStyles().then(setCaptionStyles).catch(() => {});
    api.brandKits().then(setBrandKits).catch(() => {});
  }, []);

  async function handleFiles(fileList) {
    const files = Array.from(fileList || []);
    if (files.length === 0) return;
    setError(null);
    setUploading(true);
    try {
      for (const file of files) {
        const info = await api.uploadImage(file);
        setPhotos((prev) => [...prev, { ...info, caption: "" }]);
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setUploading(false);
    }
  }

  function updateCaption(assetId, caption) {
    setPhotos((prev) => prev.map((p) => (p.asset_id === assetId ? { ...p, caption } : p)));
  }

  function removePhoto(assetId) {
    setPhotos((prev) => prev.filter((p) => p.asset_id !== assetId));
  }

  function move(index, dir) {
    setPhotos((prev) => {
      const next = [...prev];
      const j = index + dir;
      if (j < 0 || j >= next.length) return prev;
      [next[index], next[j]] = [next[j], next[index]];
      return next;
    });
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    if (photos.length === 0) return setError("Upload at least one photo.");

    setSubmitting(true);
    setGenerating(true);
    try {
      const record = await api.createSlideshow({
        items: photos.map(({ asset_id, caption }) => ({ asset_id, caption: caption.trim() || undefined })),
        title: title.trim() || undefined,
        template,
        aspect_ratio: aspectRatio,
        music,
        music_style: musicStyle,
        captions,
        caption_style: captionStyle,
        brand_kit_id: brandKitId || undefined,
      });
      setJobId(record.id);
    } catch (e) {
      setError(e.message);
      setGenerating(false);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="split-layout-wide">
      <Card>
        <div style={{ fontSize: 15, fontWeight: 700, marginBottom: 4 }}>Slideshow</div>
        <div style={{ fontSize: 12.5, color: "var(--text-faint)", marginBottom: 16 }}>
          Your own photos, dropped straight into a template's transitions, timing, and music — no AI script, no narration.
        </div>

        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <Field label="Title (optional)">
            <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Auto-generated if left blank" />
          </Field>

          <Field label="Photos" hint="Upload in the order you want them to appear — reorder with the arrows below.">
            <input type="file" accept="image/png,image/jpeg,image/webp" multiple disabled={uploading}
                   onChange={(e) => { handleFiles(e.target.files); e.target.value = ""; }} />
            {uploading && <div style={{ fontSize: 12, color: "var(--text-faint)", marginTop: 6 }}>Uploading...</div>}
          </Field>

          {photos.length > 0 && (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {photos.map((p, i) => (
                <div key={p.asset_id} style={{ display: "flex", gap: 10, alignItems: "center" }}>
                  <img src={mediaUrl(p.url)} alt="" style={{ width: 54, height: 54, borderRadius: 8, objectFit: "cover" }} />
                  <div style={{ display: "flex", flexDirection: "column", gap: 2, fontSize: 11, color: "var(--text-faint)" }}>
                    <button type="button" onClick={() => move(i, -1)} disabled={i === 0} style={btnGhost}>↑</button>
                    <button type="button" onClick={() => move(i, 1)} disabled={i === photos.length - 1} style={btnGhost}>↓</button>
                  </div>
                  <input
                    value={p.caption}
                    onChange={(e) => updateCaption(p.asset_id, e.target.value)}
                    placeholder={`Caption for slide ${i + 1} (optional)`}
                    style={{ flex: 1 }}
                  />
                  <button type="button" onClick={() => removePhoto(p.asset_id)} style={{ ...btnGhost, color: "var(--danger)" }}>Remove</button>
                </div>
              ))}
            </div>
          )}

          <Field label="Aspect ratio">
            <AspectRatioPicker value={aspectRatio} onChange={setAspectRatio} />
          </Field>

          <Field label="Brand Kit (optional)">
            <select value={brandKitId} onChange={(e) => setBrandKitId(e.target.value)}>
              <option value="">None</option>
              {brandKits.map((k) => (
                <option key={k.id} value={k.id}>{k.name}</option>
              ))}
            </select>
          </Field>

          <Field label="Template" hint="Also sets the per-slide duration — faster templates show each photo for less time.">
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(180px, 1fr))", gap: 8 }}>
              {templates.map((tpl) => (
                <label
                  key={tpl.key}
                  style={{
                    display: "flex", flexDirection: "column", gap: 4, padding: "8px 10px", borderRadius: 9,
                    border: template === tpl.key ? "1.5px solid var(--accent)" : "1px solid var(--border)",
                    background: template === tpl.key ? "rgba(124,92,255,0.10)" : "var(--bg-elevated)", cursor: "pointer",
                  }}
                >
                  <span style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13, fontWeight: 600, color: "var(--text)" }}>
                    <input type="radio" name="slideTemplate" checked={template === tpl.key} onChange={() => setTemplate(tpl.key)} style={{ width: "auto" }} />
                    {tpl.label}
                  </span>
                  <span style={{ fontSize: 11.5, color: "var(--text-faint)" }}>{tpl.description}</span>
                </label>
              ))}
            </div>
          </Field>

          <div style={{ display: "flex", gap: 20 }}>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13.5, color: "var(--text-dim)" }}>
              <input type="checkbox" checked={captions} onChange={(e) => setCaptions(e.target.checked)} style={{ width: "auto" }} />
              Show captions
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13.5, color: "var(--text-dim)" }}>
              <input type="checkbox" checked={music} onChange={(e) => setMusic(e.target.checked)} style={{ width: "auto" }} />
              Background music
            </label>
          </div>

          {captions && (
            <Field label="Caption style">
              <select value={captionStyle} onChange={(e) => setCaptionStyle(e.target.value)}>
                {captionStyles.map((s) => (
                  <option key={s.key} value={s.key}>{s.label} — {s.description}</option>
                ))}
              </select>
            </Field>
          )}

          {music && (
            <Field label="Music style">
              <select value={musicStyle} onChange={(e) => setMusicStyle(e.target.value)}>
                <option value="auto">Auto</option>
                {musicStyles.map((s) => (
                  <option key={s.key} value={s.key}>{s.label} — {s.mood}</option>
                ))}
              </select>
            </Field>
          )}

          {error && <div style={{ color: "var(--danger)", fontSize: 13 }}>{error}</div>}

          <button type="submit" disabled={generating} style={{ ...btnPrimary, opacity: generating ? 0.7 : 1 }}>
            {submitting ? "Starting..." : generating ? "Generating slideshow..." : "Generate slideshow"}
          </button>
          <QuoteHint quote={quote} showFree />
        </form>
      </Card>

      <Card style={{ position: "sticky", top: 20, minHeight: 300 }}>
        {jobId ? (
          <JobTracker jobId={jobId} onDone={() => setGenerating(false)} />
        ) : (
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", height: 260, gap: 10, color: "var(--text-faint)", textAlign: "center" }}>
            <GlyphBubble name="image" />
            <div>Your slideshow will appear here</div>
          </div>
        )}
      </Card>
    </div>
  );
}
