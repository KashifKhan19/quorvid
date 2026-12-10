const OPTIONS = [
  { value: "9:16", label: "Shorts / Reels", sub: "9:16 vertical", w: 27, h: 48 },
  { value: "16:9", label: "YouTube", sub: "16:9 widescreen", w: 48, h: 27 },
  { value: "1:1", label: "Instagram feed", sub: "1:1 square", w: 38, h: 38 },
];

// AI video clips: the seven shapes the video model supports.
export const AI_VIDEO_OPTIONS = [
  { value: "16:9", label: "Widescreen", sub: "16:9 · YouTube", w: 48, h: 27 },
  { value: "9:16", label: "Vertical", sub: "9:16 · Shorts/Reels", w: 27, h: 48 },
  { value: "1:1", label: "Square", sub: "1:1 · Instagram", w: 38, h: 38 },
  { value: "4:3", label: "Classic", sub: "4:3", w: 44, h: 33 },
  { value: "3:4", label: "Tall", sub: "3:4", w: 33, h: 44 },
  { value: "21:9", label: "Cinematic", sub: "21:9 · banner", w: 48, h: 21 },
  { value: "9:21", label: "Ultra tall", sub: "9:21", w: 21, h: 48 },
];

// Every ratio the Image Generator offers (videos use the three above).
export const IMAGE_OPTIONS = [
  { value: "1:1", label: "Square", sub: "1:1 · Instagram", w: 38, h: 38 },
  { value: "16:9", label: "Widescreen", sub: "16:9 · YouTube", w: 48, h: 27 },
  { value: "9:16", label: "Vertical", sub: "9:16 · Shorts/Reels", w: 27, h: 48 },
  { value: "4:5", label: "Portrait", sub: "4:5 · Instagram feed", w: 34, h: 42 },
  { value: "5:4", label: "Landscape", sub: "5:4", w: 42, h: 34 },
  { value: "3:2", label: "Photo", sub: "3:2 · classic", w: 45, h: 30 },
  { value: "2:3", label: "Tall photo", sub: "2:3 · Pinterest", w: 30, h: 45 },
  { value: "21:9", label: "Cinematic", sub: "21:9 · banner", w: 48, h: 21 },
  { value: "9:21", label: "Ultra tall", sub: "9:21", w: 21, h: 48 },
];

export default function AspectRatioPicker({ value, onChange, options = OPTIONS }) {
  return (
    <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
      {options.map((opt) => {
        const active = value === opt.value;
        return (
          <button
            key={opt.value}
            type="button"
            onClick={() => onChange(opt.value)}
            style={{
              flex: "1 1 100px",
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              gap: 8,
              padding: "14px 8px",
              borderRadius: "var(--radius-sm)",
              border: active ? "1.5px solid var(--accent)" : "1px solid var(--border)",
              background: active ? "rgba(124,92,255,0.10)" : "var(--bg-elevated)",
              transition: "all 0.15s ease",
            }}
          >
            <div
              style={{
                width: 48,
                height: 48,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              <div
                style={{
                  width: opt.w,
                  height: opt.h,
                  borderRadius: 4,
                  border: `2px solid ${active ? "var(--accent)" : "var(--text-faint)"}`,
                  background: active ? "rgba(124,92,255,0.18)" : "transparent",
                }}
              />
            </div>
            <div style={{ textAlign: "center" }}>
              <div style={{ fontSize: 12.5, fontWeight: 600, color: active ? "var(--text)" : "var(--text-dim)" }}>
                {opt.label}
              </div>
              <div style={{ fontSize: 11, color: "var(--text-faint)" }}>{opt.sub}</div>
            </div>
          </button>
        );
      })}
    </div>
  );
}
