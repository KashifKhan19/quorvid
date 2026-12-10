import Icon from "./Icon";

// Tinted round icon used on empty / unavailable states -- replaces the 34px emoji that
// clashed with the stroke-icon design everywhere else in the app.
export default function GlyphBubble({ name, size = 52, style }) {
  return (
    <div
      aria-hidden="true"
      style={{
        width: size, height: size, borderRadius: "50%", margin: "0 auto",
        background: "rgba(124, 92, 255, 0.12)", border: "1px solid rgba(124, 92, 255, 0.28)",
        color: "var(--accent)", display: "flex", alignItems: "center", justifyContent: "center",
        ...style,
      }}
    >
      <Icon name={name} size={Math.round(size * 0.46)} />
    </div>
  );
}
