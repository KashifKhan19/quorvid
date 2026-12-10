import { useEffect, useState } from "react";
import { api, mediaUrl } from "../api";
import Card from "./Card";
import Icon from "./Icon";
import GlyphBubble from "./GlyphBubble";
import QuoteHint, { useQuote } from "./billing/QuoteHint";
import Field from "./Field";
import AspectRatioPicker from "./AspectRatioPicker";
import JobTracker from "./JobTracker";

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

export default function CreatePage({ onNewJob }) {
  const [mode, setMode] = useState("prompt");
  const [prompt, setPrompt] = useState("");
  const [script, setScript] = useState("");
  const [title, setTitle] = useState("");
  const [videoType, setVideoType] = useState("explainer");
  const [aspectRatio, setAspectRatio] = useState("9:16");
  const [duration, setDuration] = useState(45);
  const [voice, setVoice] = useState("auto");
  const [narrationStyle, setNarrationStyle] = useState("balanced");
  const [narrationQuality, setNarrationQuality] = useState("best");
  const [visualSource, setVisualSource] = useState("auto");
  const [captions, setCaptions] = useState(true);
  const [music, setMusic] = useState(true);
  const [musicStyle, setMusicStyle] = useState("auto");
  const [musicStyles, setMusicStyles] = useState([]);
  const [captionStyle, setCaptionStyle] = useState("bold");
  const [captionStyles, setCaptionStyles] = useState([]);
  const [template, setTemplate] = useState("classic");
  const [templates, setTemplates] = useState([]);
  const [extraAspectRatios, setExtraAspectRatios] = useState([]); // additional ratios rendered alongside the primary one
  const [brandKitId, setBrandKitId] = useState("");
  const [brandKits, setBrandKits] = useState([]);
  const [recipes, setRecipes] = useState([]);
  const [recipeName, setRecipeName] = useState("");
  const [savingRecipe, setSavingRecipe] = useState(false);
  const [voices, setVoices] = useState([]);
  const [clonedVoices, setClonedVoices] = useState([]);
  const [libraryVoices, setLibraryVoices] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [generating, setGenerating] = useState(false); // true from submit until the job finishes (completed/failed)
  const [error, setError] = useState(null);
  const [jobId, setJobId] = useState(null);
  const [referenceImages, setReferenceImages] = useState([]); // {asset_id, filename, url, description}
  const [uploadingImage, setUploadingImage] = useState(false);
  const [imagesOnly, setImagesOnly] = useState(false); // build the whole video around uploaded images, no stock/AI visuals at all

  // Live price of what is on screen (worked out by the server, same code that charges it).
  const quote = useQuote({
    kind: "video", mode, script: mode === "script" ? script : null,
    target_duration_seconds: mode === "script" ? 60 : duration, voice, narration_quality: narrationQuality,
    visual_source: imagesOnly ? "stock" : visualSource, video_type: videoType, music, music_style: musicStyle,
  });
  const premiumVoice = quote ? quote.premium_voice : voice.startsWith("elevenlabs:");

  useEffect(() => {
    if (referenceImages.length === 0 && imagesOnly) setImagesOnly(false);
  }, [referenceImages.length, imagesOnly]);

  useEffect(() => {
    setExtraAspectRatios((prev) => prev.filter((ar) => ar !== aspectRatio));
  }, [aspectRatio]);

  useEffect(() => {
    api.voices().then(setVoices).catch(() => {});
    api.clonedVoices().then(setClonedVoices).catch(() => {});
    api.libraryVoices().then(setLibraryVoices).catch(() => {});
    api.musicStylesWithAi().then(setMusicStyles).catch(() => {});
    api.captionStyles().then(setCaptionStyles).catch(() => {});
    api.templates().then(setTemplates).catch(() => {});
    api.brandKits().then(setBrandKits).catch(() => {});
    api.recipes().then(setRecipes).catch(() => {});
  }, []);

  const filteredVoices = voices.filter((v) => v.style_tags?.includes(videoType) || videoType === "custom");

  function toggleExtraAspectRatio(ar) {
    setExtraAspectRatios((prev) => (prev.includes(ar) ? prev.filter((x) => x !== ar) : [...prev, ar]));
  }

  function applyRecipe(recipeId) {
    const recipe = recipes.find((r) => r.id === recipeId);
    if (!recipe) return;
    const s = recipe.settings || {};
    if (s.video_type) setVideoType(s.video_type);
    if (s.aspect_ratio) setAspectRatio(s.aspect_ratio);
    if (s.voice) setVoice(s.voice);
    if (s.narration_style) setNarrationStyle(s.narration_style);
    if (s.narration_quality) setNarrationQuality(s.narration_quality);
    if (s.visual_source) setVisualSource(s.visual_source);
    if (typeof s.music === "boolean") setMusic(s.music);
    if (s.music_style) setMusicStyle(s.music_style);
    if (typeof s.captions === "boolean") setCaptions(s.captions);
    if (s.caption_style) setCaptionStyle(s.caption_style);
    if (s.extra_aspect_ratios) setExtraAspectRatios(s.extra_aspect_ratios);
    if (s.brand_kit_id !== undefined) setBrandKitId(s.brand_kit_id || "");
    if (s.template) setTemplate(s.template);
  }

  async function handleSaveRecipe() {
    if (!recipeName.trim()) return setError("Name the recipe first.");
    setSavingRecipe(true);
    setError(null);
    try {
      await api.saveRecipe({
        name: recipeName.trim(),
        settings: {
          video_type: videoType, aspect_ratio: aspectRatio, voice, visual_source: visualSource,
          narration_style: narrationStyle, narration_quality: narrationQuality,
          music, music_style: musicStyle, captions, caption_style: captionStyle,
          extra_aspect_ratios: extraAspectRatios, brand_kit_id: brandKitId || null, template,
        },
      });
      setRecipeName("");
      api.recipes().then(setRecipes).catch(() => {});
    } catch (e) {
      setError(e.message);
    } finally {
      setSavingRecipe(false);
    }
  }

  async function handleImageFiles(fileList) {
    const files = Array.from(fileList || []);
    if (files.length === 0) return;
    setError(null);
    setUploadingImage(true);
    try {
      for (const file of files) {
        const info = await api.uploadImage(file);
        setReferenceImages((prev) => [...prev, { ...info, description: "" }]);
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setUploadingImage(false);
    }
  }

  function updateImageDescription(assetId, description) {
    setReferenceImages((prev) => prev.map((img) => (img.asset_id === assetId ? { ...img, description } : img)));
  }

  function removeImage(assetId) {
    setReferenceImages((prev) => prev.filter((img) => img.asset_id !== assetId));
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    if (mode === "prompt" && !prompt.trim()) return setError("Enter a topic or prompt.");
    if (mode === "script" && !script.trim()) return setError("Paste your script.");

    setSubmitting(true);
    setGenerating(true);
    try {
      const record = await api.createVideo({
        mode,
        prompt: mode === "prompt" ? prompt.trim() : undefined,
        script: mode === "script" ? script.trim() : undefined,
        title: title.trim() || undefined,
        video_type: videoType,
        aspect_ratio: aspectRatio,
        target_duration_seconds: duration,
        voice,
        narration_style: narrationStyle,
        narration_quality: narrationQuality,
        visual_source: visualSource,
        captions,
        music,
        music_style: musicStyle,
        caption_style: captionStyle,
        template,
        extra_aspect_ratios: extraAspectRatios,
        brand_kit_id: brandKitId || undefined,
        reference_images: referenceImages
          .filter((img) => imagesOnly || img.description.trim())
          .map(({ asset_id, description }) => ({ asset_id, description: description.trim() })),
        images_only: imagesOnly,
      });
      setJobId(record.id);
      onNewJob?.(record.id);
    } catch (e) {
      setError(e.message);
      setGenerating(false);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="split-layout">
      <Card>
        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button type="button" style={segBtn(mode === "prompt")} onClick={() => setMode("prompt")}>
              <Icon name="sparkles" size={15} style={{ marginRight: 7, verticalAlign: "-3px" }} />Write for me
            </button>
            <button type="button" style={segBtn(mode === "script")} onClick={() => setMode("script")}>
              <Icon name="edit" size={15} style={{ marginRight: 7, verticalAlign: "-3px" }} />I have a script
            </button>
          </div>

          {mode === "prompt" ? (
            <Field label="Topic / idea" hint="Be as specific as you like — a title, a question, a story premise.">
              <textarea
                rows={3}
                placeholder="e.g. 'The rise and fall of the Byzantine Empire' or '5 productivity habits that actually work'"
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
              />
            </Field>
          ) : (
            <Field label="Your script" hint="Separate scenes with a blank line — each paragraph becomes one visual scene.">
              <textarea
                rows={8}
                placeholder={"Deep in the Amazon rainforest, scientists discovered something unexpected.\n\nA new species of frog, glowing faintly under UV light..."}
                value={script}
                onChange={(e) => setScript(e.target.value)}
              />
            </Field>
          )}

          <Field label="Title (optional)">
            <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Auto-generated if left blank" />
          </Field>

          <Field label="Video type">
            <div style={{ display: "flex", flexWrap: "wrap", gap: 7 }}>
              {VIDEO_TYPES.map((t) => (
                <button
                  key={t.value}
                  type="button"
                  onClick={() => setVideoType(t.value)}
                  style={{
                    padding: "7px 13px",
                    borderRadius: 999,
                    fontSize: 12.5,
                    fontWeight: 600,
                    border: videoType === t.value ? "1.5px solid var(--accent)" : "1px solid var(--border)",
                    background: videoType === t.value ? "rgba(124,92,255,0.12)" : "var(--bg-elevated)",
                    color: videoType === t.value ? "var(--text)" : "var(--text-dim)",
                  }}
                >
                  {t.label}
                </button>
              ))}
            </div>
            {(videoType === "movie_explainer" || videoType === "game_lore") && (
              <div style={{ fontSize: 11.5, color: "var(--text-faint)", marginTop: 6 }}>
                Original analysis/recap narration in your own words, paired with mood-matching stock
                footage or AI-generated art — never actual clips or screenshots from the film/game
                (using real copyrighted footage risks copyright strikes and channel termination).
              </div>
            )}
          </Field>

          <Field label="Aspect ratio">
            <AspectRatioPicker value={aspectRatio} onChange={setAspectRatio} />
          </Field>

          <Field label="Also export as (optional)" hint="One job, every platform — renders the same script/voice/music re-cropped to these too.">
            <div style={{ display: "flex", gap: 16 }}>
              {["9:16", "16:9", "1:1"].filter((ar) => ar !== aspectRatio).map((ar) => (
                <label key={ar} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13, color: "var(--text-dim)" }}>
                  <input type="checkbox" checked={extraAspectRatios.includes(ar)} onChange={() => toggleExtraAspectRatio(ar)} style={{ width: "auto" }} />
                  {ar}
                </label>
              ))}
            </div>
          </Field>

          <Field label="Brand Kit (optional)" hint="Applies its logo watermark, outro, and default voice/music/caption style.">
            <select value={brandKitId} onChange={(e) => setBrandKitId(e.target.value)}>
              <option value="">None</option>
              {brandKits.map((k) => (
                <option key={k.id} value={k.id}>{k.name}</option>
              ))}
            </select>
          </Field>

          <Field label="Video template" hint="Controls the transition between scenes and the pan/zoom intensity — the editing look of your video.">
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
                    <input type="radio" name="template" checked={template === tpl.key} onChange={() => setTemplate(tpl.key)} style={{ width: "auto" }} />
                    {tpl.label}
                  </span>
                  <span style={{ fontSize: 11.5, color: "var(--text-faint)" }}>{tpl.description}</span>
                </label>
              ))}
            </div>
          </Field>

          <Field
            label="Your own images (optional)"
            hint="Describe what each one shows — the script writer will use it for whichever scene actually matches, instead of stock/AI visuals. Scenes with no good match still get normal visuals."
          >
            <input
              type="file"
              accept="image/png,image/jpeg,image/webp"
              multiple
              disabled={uploadingImage}
              onChange={(e) => {
                handleImageFiles(e.target.files);
                e.target.value = "";
              }}
            />
            {uploadingImage && <div style={{ fontSize: 12, color: "var(--text-faint)", marginTop: 6 }}>Uploading...</div>}
            {referenceImages.length > 0 && (
              <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 10 }}>
                {referenceImages.map((img) => (
                  <div key={img.asset_id} style={{ display: "flex", gap: 10, alignItems: "center" }}>
                    <img
                      src={mediaUrl(img.url)}
                      alt={img.filename}
                      style={{ width: 44, height: 44, objectFit: "cover", borderRadius: 6, border: "1px solid var(--border)", flexShrink: 0 }}
                    />
                    <input
                      type="text"
                      placeholder="What's in this image? e.g. 'my dog Max sitting in the park'"
                      value={img.description}
                      onChange={(e) => updateImageDescription(img.asset_id, e.target.value)}
                      style={{ flex: 1 }}
                    />
                    <button
                      type="button"
                      onClick={() => removeImage(img.asset_id)}
                      style={{ border: "none", background: "none", color: "var(--text-faint)", fontSize: 16, cursor: "pointer", padding: "0 4px" }}
                      aria-label="Remove image"
                    >
                      ×
                    </button>
                  </div>
                ))}
              </div>
            )}
            {referenceImages.length > 0 && (
              <label
                style={{
                  display: "flex", alignItems: "flex-start", gap: 8, fontSize: 12.5,
                  color: "var(--text-dim)", marginTop: 12, cursor: "pointer",
                }}
              >
                <input
                  type="checkbox"
                  checked={imagesOnly}
                  onChange={(e) => setImagesOnly(e.target.checked)}
                  style={{ width: "auto", marginTop: 2 }}
                />
                <span>
                  <strong style={{ color: "var(--text)" }}>Use my images for visuals only</strong> — no
                  stock footage or AI art at all.{" "}
                  {mode === "prompt"
                    ? "The script will be written around your images: one scene per image, in whichever order tells the best story."
                    : "Your script stays as written — any scene the images can't clearly match falls back to reusing your photos rather than sourcing an outside visual."}
                </span>
              </label>
            )}
          </Field>

          {mode === "prompt" && (
            <Field label={`Target length: ~${duration}s`}>
              <input type="range" min={15} max={300} step={5} value={duration} onChange={(e) => setDuration(Number(e.target.value))} />
            </Field>
          )}

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14 }}>
            <Field label="Voice">
              <select value={voice} onChange={(e) => setVoice(e.target.value)}>
                <option value="auto">{quote?.premium_voice ? `Premium voice — auto-picked for ${videoType}` : `Auto (recommended for ${videoType})`}</option>
                <option value="standard">Standard voice — free, auto-picked</option>
                {(filteredVoices.length ? filteredVoices : voices).map((v) => (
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
            <Field
              label="Visuals"
              hint={
                imagesOnly
                  ? "Disabled — using your images only."
                  : visualSource === "ai_video"
                  ? "Real per-second cost — every scene generates an actual AI video clip, not a static image."
                  : visualSource === "ai"
                  ? "Every scene gets its own AI-generated image — adds credits per image (shown below)."
                  : undefined
              }
            >
              <select value={visualSource} onChange={(e) => setVisualSource(e.target.value)} disabled={imagesOnly}>
                <option value="auto">Auto (best available)</option>
                <option value="stock">Stock footage/photos only</option>
                <option value="ai">AI-generated images</option>
                <option value="ai_video">AI-generated video clips (paid, per-second)</option>
              </select>
            </Field>
          </div>

          {premiumVoice && voice !== "standard" && (
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14 }}>
              <Field label="Narration style" hint="Expressive suits Shorts and storytelling; Steady suits explainers.">
                <select value={narrationStyle} onChange={(e) => setNarrationStyle(e.target.value)}>
                  <option value="balanced">Balanced</option>
                  <option value="expressive">Expressive — livelier, a touch faster</option>
                  <option value="steady">Steady — calm and even</option>
                </select>
              </Field>
              <Field label="Voice quality" hint="Fast costs about half as many credits per minute and is slightly less expressive.">
                <select value={narrationQuality} onChange={(e) => setNarrationQuality(e.target.value)}>
                  <option value="best">Best quality</option>
                  <option value="fast">Fast</option>
                </select>
              </Field>
            </div>
          )}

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
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <div style={{ fontSize: 12.5, color: "var(--text-faint)" }}>
                Music style — 100% generated, no-copyright by construction. Mixed under your narration so vocals stay clear.
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(180px, 1fr))", gap: 8 }}>
                <label
                  style={{
                    display: "flex", flexDirection: "column", gap: 4, padding: "8px 10px", borderRadius: 9,
                    border: musicStyle === "auto" ? "1.5px solid var(--accent)" : "1px solid var(--border)",
                    background: musicStyle === "auto" ? "rgba(124,92,255,0.10)" : "var(--bg-elevated)", cursor: "pointer",
                  }}
                >
                  <span style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13, fontWeight: 600, color: "var(--text)" }}>
                    <input type="radio" name="musicStyle" checked={musicStyle === "auto"} onChange={() => setMusicStyle("auto")} style={{ width: "auto" }} />
                    Auto
                  </span>
                  <span style={{ fontSize: 11.5, color: "var(--text-faint)" }}>Matches the video type</span>
                </label>
                {musicStyles.map((s) => (
                  <label
                    key={s.key}
                    style={{
                      display: "flex", flexDirection: "column", gap: 4, padding: "8px 10px", borderRadius: 9,
                      border: musicStyle === s.key ? "1.5px solid var(--accent)" : "1px solid var(--border)",
                      background: musicStyle === s.key ? "rgba(124,92,255,0.10)" : "var(--bg-elevated)", cursor: "pointer",
                    }}
                  >
                    <span style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13, fontWeight: 600, color: "var(--text)" }}>
                      <input type="radio" name="musicStyle" checked={musicStyle === s.key} onChange={() => setMusicStyle(s.key)} style={{ width: "auto" }} />
                      {s.label}
                    </span>
                    <span style={{ fontSize: 11.5, color: "var(--text-faint)" }}>{s.mood}</span>
                    {s.preview_url && <audio src={mediaUrl(s.preview_url)} controls preload="none" style={{ width: "100%", height: 28 }} />}
                  </label>
                ))}
              </div>
            </div>
          )}

          <Field label="Recipes" hint="Save this combination of settings for one-click reuse next time.">
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              {recipes.length > 0 && (
                <select defaultValue="" onChange={(e) => { if (e.target.value) applyRecipe(e.target.value); e.target.value = ""; }}>
                  <option value="" disabled>Load a recipe...</option>
                  {recipes.map((r) => (
                    <option key={r.id} value={r.id}>{r.name}</option>
                  ))}
                </select>
              )}
              <input
                value={recipeName}
                onChange={(e) => setRecipeName(e.target.value)}
                placeholder="Recipe name"
                style={{ width: 160 }}
              />
              <button type="button" onClick={handleSaveRecipe} disabled={savingRecipe} style={{ ...segBtn(false), flex: "none", padding: "8px 14px" }}>
                {savingRecipe ? "Saving..." : "Save as recipe"}
              </button>
            </div>
          </Field>

          {error && <div style={{ color: "var(--danger)", fontSize: 13 }}>{error}</div>}

          <button type="submit" disabled={generating} style={{ ...btnPrimary, opacity: generating ? 0.7 : 1 }}>
            {submitting ? "Starting..." : generating ? "Generating video..." : "Generate video"}
          </button>
          <QuoteHint quote={quote} showFree />
        </form>
      </Card>

      <Card style={{ position: "sticky", top: 20, minHeight: 300 }}>
        {jobId ? (
          <JobTracker jobId={jobId} onDone={() => setGenerating(false)} />
        ) : (
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              height: 260,
              gap: 10,
              color: "var(--text-faint)",
              textAlign: "center",
            }}
          >
            <GlyphBubble name="film" />
            <div style={{ fontSize: 13.5 }}>Your generated video will appear here</div>
          </div>
        )}
      </Card>
    </div>
  );
}
