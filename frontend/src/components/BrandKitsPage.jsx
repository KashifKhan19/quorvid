import { useEffect, useState } from "react";
import { api, mediaUrl } from "../api";
import Card from "./Card";
import Icon from "./Icon";
import Field from "./Field";

const btnPrimary = {
  padding: "10px 18px",
  borderRadius: 10,
  border: "none",
  background: "var(--accent-gradient)",
  color: "#fff",
  fontWeight: 650,
  fontSize: 13.5,
};

const btnGhost = {
  padding: "8px 14px",
  borderRadius: 9,
  border: "1px solid var(--border)",
  background: "var(--bg-elevated)",
  color: "var(--text-dim)",
  fontSize: 12.5,
  fontWeight: 600,
};

export default function BrandKitsPage() {
  const [kits, setKits] = useState([]);
  const [musicStyles, setMusicStyles] = useState([]);
  const [captionStyles, setCaptionStyles] = useState([]);
  const [name, setName] = useState("");
  const [defaultVoice, setDefaultVoice] = useState("auto");
  const [defaultMusicStyle, setDefaultMusicStyle] = useState("auto");
  const [defaultCaptionStyle, setDefaultCaptionStyle] = useState("bold");
  const [outroText, setOutroText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  function refresh() {
    api.brandKits().then(setKits).catch(() => {});
  }

  useEffect(() => {
    refresh();
    api.musicStyles().then(setMusicStyles).catch(() => {});
    api.captionStyles().then(setCaptionStyles).catch(() => {});
  }, []);

  async function handleCreate(e) {
    e.preventDefault();
    if (!name.trim()) return setError("Give the Brand Kit a name.");
    setSubmitting(true);
    setError(null);
    try {
      await api.createBrandKit({
        name: name.trim(),
        default_voice: defaultVoice,
        default_music_style: defaultMusicStyle,
        default_caption_style: defaultCaptionStyle,
        outro_text: outroText.trim() || null,
      });
      setName("");
      setOutroText("");
      refresh();
    } catch (e) {
      setError(e.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleLogoUpload(kitId, file) {
    if (!file) return;
    try {
      await api.uploadBrandKitLogo(kitId, file);
      refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function handleDelete(kitId) {
    try {
      await api.deleteBrandKit(kitId);
      refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      <Card>
        <div style={{ fontSize: 15, fontWeight: 700, marginBottom: 4 }}>Brand Kits</div>
        <div style={{ fontSize: 12.5, color: "var(--text-faint)", marginBottom: 16 }}>
          Save a logo + default voice/music/caption style + closing outro text once — pick it on the Create
          page and every new video applies it automatically. The logo is watermarked onto the finished video.
        </div>

        <form onSubmit={handleCreate} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12 }}>
            <Field label="Name">
              <input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. 'Main Channel'" />
            </Field>
            <Field label="Default voice">
              <select value={defaultVoice} onChange={(e) => setDefaultVoice(e.target.value)}>
                <option value="auto">Auto</option>
              </select>
            </Field>
            <Field label="Default music style">
              <select value={defaultMusicStyle} onChange={(e) => setDefaultMusicStyle(e.target.value)}>
                <option value="auto">Auto</option>
                {musicStyles.map((s) => (
                  <option key={s.key} value={s.key}>{s.label}</option>
                ))}
              </select>
            </Field>
            <Field label="Default caption style">
              <select value={defaultCaptionStyle} onChange={(e) => setDefaultCaptionStyle(e.target.value)}>
                {captionStyles.map((s) => (
                  <option key={s.key} value={s.key}>{s.label}</option>
                ))}
              </select>
            </Field>
          </div>
          <Field label="Outro text (optional)" hint="Shown as a closing title card over the last ~2.5s, e.g. a handle or CTA.">
            <input value={outroText} onChange={(e) => setOutroText(e.target.value)} placeholder="e.g. 'Follow for more!'" maxLength={200} />
          </Field>
          {error && <div style={{ color: "var(--danger)", fontSize: 13 }}>{error}</div>}
          <button type="submit" disabled={submitting} style={{ ...btnPrimary, alignSelf: "flex-start", opacity: submitting ? 0.7 : 1 }}>
            {submitting ? "Creating..." : "Create Brand Kit"}
          </button>
        </form>
      </Card>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 14 }}>
        {kits.map((kit) => (
          <Card key={kit.id} style={{ padding: 16, display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              {kit.logo_url ? (
                <img src={mediaUrl(kit.logo_url)} alt="" style={{ width: 40, height: 40, borderRadius: 8, objectFit: "cover", background: "var(--bg-elevated)" }} />
              ) : (
                <div style={{ width: 40, height: 40, borderRadius: 8, background: "var(--bg-elevated)", display: "flex", alignItems: "center", justifyContent: "center", color: "var(--accent)" }}><Icon name="palette" size={18} /></div>
              )}
              <div style={{ fontSize: 14, fontWeight: 700 }}>{kit.name}</div>
            </div>
            <div style={{ fontSize: 11.5, color: "var(--text-faint)" }}>
              Voice: {kit.default_voice} · Music: {kit.default_music_style} · Captions: {kit.default_caption_style}
            </div>
            {kit.outro_text && <div style={{ fontSize: 11.5, color: "var(--text-faint)" }}>Outro: "{kit.outro_text}"</div>}
            <label style={{ ...btnGhost, textAlign: "center", cursor: "pointer" }}>
              {kit.logo_url ? "Replace logo" : "Upload logo"}
              <input type="file" accept="image/png,image/jpeg,image/webp,image/svg+xml" style={{ display: "none" }}
                     onChange={(e) => handleLogoUpload(kit.id, e.target.files?.[0])} />
            </label>
            <button onClick={() => handleDelete(kit.id)} style={{ ...btnGhost, color: "var(--danger)" }}>Delete</button>
          </Card>
        ))}
        {kits.length === 0 && (
          <div style={{ color: "var(--text-faint)", fontSize: 13, padding: 20 }}>No Brand Kits yet — create one above.</div>
        )}
      </div>
    </div>
  );
}
