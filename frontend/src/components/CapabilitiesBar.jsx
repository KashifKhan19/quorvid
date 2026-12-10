import { useState } from "react";
import Icon from "./Icon";

const ITEMS = [
  { key: "llm_configured", label: "AI script writing", hint: "Add your writing key in backend/.env for smarter, more natural scripts" },
  { key: "elevenlabs_configured", label: "Studio voices", hint: "Add your premium voice key in backend/.env for studio-quality narration and voice cloning" },
  { key: "pexels_configured", label: "Stock footage & photos", hint: "Add your stock media key in backend/.env for real footage and photos" },
  { key: "pixabay_configured", label: "Extended stock library", hint: "Add your extended stock media key in backend/.env for more footage/photo coverage" },
  { key: "ai_images_configured", label: "AI image generation", hint: "Add your image-generation key in backend/.env for AI-illustrated visuals" },
  { key: "ai_video_configured", label: "AI video clips", hint: "Add your video-generation key in backend/.env for real AI-generated video clips (paid, per-second billed)" },
];

// Compact, collapsible status widget for the sidebar -- previously a wide chip bar that
// dominated the header.
export default function CapabilitiesBar({ capabilities }) {
  const [open, setOpen] = useState(false);
  if (!capabilities) return null;
  const activeCount = ITEMS.filter((i) => capabilities[i.key]).length;
  const allOn = activeCount === ITEMS.length;

  return (
    <div className="integrations">
      <button className="integrations-head" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        <span className="dot" style={{ background: allOn ? "var(--success)" : "var(--warning)", boxShadow: `0 0 8px ${allOn ? "var(--success)" : "var(--warning)"}` }} />
        <span style={{ flex: 1 }}>
          {activeCount}/{ITEMS.length} integrations active
        </span>
        <Icon name="chevron" size={14} style={{ transform: open ? "rotate(180deg)" : "none", transition: "transform 0.2s" }} />
      </button>
      {open && (
        <div className="integrations-list">
          {ITEMS.map((item) => {
            const on = !!capabilities[item.key];
            return (
              <div key={item.key} className="integration-row" title={on ? `${item.label}: active` : `${item.label}: ${item.hint}`}>
                <span className="dot" style={{ background: on ? "var(--success)" : "var(--border-strong)" }} />
                <span style={{ color: on ? "var(--text-dim)" : "var(--text-faint)" }}>{item.label}</span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
