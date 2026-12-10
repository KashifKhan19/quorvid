import { useState } from "react";

export const usd = (cents, digits = 2) => {
  const n = (cents || 0) / 100;
  return (n < 0 ? "-" : "") + "$" + Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
};
export const num = (n) => (n || 0).toLocaleString("en-US");
export const when = (iso) => (iso ? new Date(iso).toLocaleString("en-GB", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "-");
export const day = (iso) => (iso ? new Date(iso).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : "-");
export const ago = (iso) => {
  if (!iso) return "never";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 90) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
};

const FEATURE_NAMES = {
  video: "Videos", slideshow: "Slideshows", audio: "Script to audio", translation: "Dubbing (premium voice)", translation_basic: "Dubbing (free voice)",
  image: "AI images", thumbnail: "Thumbnails", image_upscale: "Upscale", image_remove_bg: "Remove background", ai_video: "AI video clips",
  ai_video_hd: "AI video clips HD", sound_effect: "Sound effects", noise_removal: "Noise removal", voice_changer: "Voice changer",
  repurpose: "Shorts from video", avatar: "Avatar", lip_sync: "Lip sync", voice_clone: "Voice clone",
  purchase: "Purchase", spend: "Spend", refund: "Refund (failed job)", signup_bonus: "Signup bonus", referral_bonus: "Referral bonus",
  admin_adjustment: "Admin adjustment", refund_clawback: "Refund clawback", refund_hold: "Refund hold", refund_hold_released: "Refund hold released",
};
export const featureName = (k) => FEATURE_NAMES[k] || k || "-";

export function ErrorBox({ message }) {
  return (
    <div className="card" style={{ borderColor: "rgba(248,113,113,0.4)", color: "var(--danger)", fontSize: 13.5 }}>{message}</div>
  );
}

export function Stat({ label, value, sub, tone, big }) {
  const color = tone === "good" ? "var(--success)" : tone === "bad" ? "var(--danger)" : "var(--text)";
  return (
    <div className="card" style={{ padding: 16 }}>
      <div style={{ fontSize: 12, color: "var(--text-faint)", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.05em", marginBottom: 8 }}>{label}</div>
      <div style={{ fontSize: big ? 30 : 24, fontWeight: 700, color, letterSpacing: "-0.02em" }}>{value}</div>
      {sub && <div style={{ fontSize: 12, color: "var(--text-faint)", marginTop: 4 }}>{sub}</div>}
    </div>
  );
}

export function Section({ title, hint, right, children }) {
  return (
    <section style={{ marginBottom: 28 }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: 12, marginBottom: 10 }}>
        <h3 style={{ fontSize: 15 }}>{title}</h3>
        {hint && <span style={{ fontSize: 12.5, color: "var(--text-faint)" }}>{hint}</span>}
        <div style={{ marginLeft: "auto" }}>{right}</div>
      </div>
      {children}
    </section>
  );
}

export function Pill({ tone = "neutral", children }) {
  return <span className={`pill pill-${tone}`}>{children}</span>;
}

// Simple bar chart (no library): one bar per day, hover for the exact value.
export function BarChart({ labels, values, color = "#7c5cff", format = (v) => v, height = 120 }) {
  const max = Math.max(1, ...values);
  const w = 600;
  const gap = 3;
  const bw = Math.max(2, (w - gap * (values.length - 1)) / values.length);
  const [hover, setHover] = useState(null);
  return (
    <div style={{ position: "relative" }}>
      <svg viewBox={`0 0 ${w} ${height}`} preserveAspectRatio="none" style={{ width: "100%", height }} role="img">
        {[0.25, 0.5, 0.75].map((f) => (
          <line key={f} x1="0" x2={w} y1={height * f} y2={height * f} stroke="var(--border-soft)" strokeWidth="1" vectorEffect="non-scaling-stroke" />
        ))}
        {values.map((v, i) => {
          const h = (v / max) * (height - 4);
          return (
            <rect
              key={i} x={i * (bw + gap)} y={height - h} width={bw} height={Math.max(h, v > 0 ? 2 : 0)} rx="1.5"
              fill={color} opacity={hover === i ? 1 : 0.8} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}
            />
          );
        })}
      </svg>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "var(--text-faint)", marginTop: 4 }}>
        <span>{labels[0] && day(labels[0])}</span>
        <span style={{ color: "var(--text-dim)", minHeight: 14 }}>{hover != null ? `${day(labels[hover])}: ${format(values[hover])}` : `peak ${format(max)}`}</span>
        <span>{labels[labels.length - 1] && day(labels[labels.length - 1])}</span>
      </div>
    </div>
  );
}

export function Modal({ title, children, onClose, width = 460 }) {
  return (
    <div
      role="dialog" aria-modal="true"
      style={{ position: "fixed", inset: 0, background: "rgba(5,7,12,0.7)", display: "flex", alignItems: "center", justifyContent: "center", padding: 20, zIndex: 50 }}
      onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      <div className="card" style={{ width, maxWidth: "100%", maxHeight: "90vh", overflow: "auto", padding: 24 }}>
        <h3 style={{ marginBottom: 14 }}>{title}</h3>
        {children}
      </div>
    </div>
  );
}

export function Field({ label, children, hint }) {
  return (
    <label style={{ display: "block", marginBottom: 14 }}>
      <div style={{ fontSize: 12.5, color: "var(--text-dim)", fontWeight: 600, marginBottom: 6 }}>{label}</div>
      {children}
      {hint && <div style={{ fontSize: 12, color: "var(--text-faint)", marginTop: 5 }}>{hint}</div>}
    </label>
  );
}
