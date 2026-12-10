const CONFIG = {
  queued: { label: "Queued", color: "#9aa1b5", bg: "rgba(154,161,181,0.14)" },
  writing_script: { label: "Writing script", color: "#7c5cff", bg: "rgba(124,92,255,0.14)" },
  generating_voice: { label: "Generating voice", color: "#38bdf8", bg: "rgba(56,189,248,0.14)" },
  sourcing_visuals: { label: "Sourcing visuals", color: "#38bdf8", bg: "rgba(56,189,248,0.14)" },
  analyzing: { label: "Analyzing", color: "#7c5cff", bg: "rgba(124,92,255,0.14)" },
  translating: { label: "Translating", color: "#7c5cff", bg: "rgba(124,92,255,0.14)" },
  rendering: { label: "Rendering", color: "#fbbf24", bg: "rgba(251,191,36,0.14)" },
  completed: { label: "Completed", color: "#34d399", bg: "rgba(52,211,153,0.14)" },
  failed: { label: "Failed", color: "#f87171", bg: "rgba(248,113,113,0.14)" },
};

export default function StatusBadge({ status }) {
  const c = CONFIG[status] || CONFIG.queued;
  const spinning = !["completed", "failed"].includes(status);
  return (
    <span
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 6,
        padding: "4px 10px",
        borderRadius: 999,
        fontSize: 12,
        fontWeight: 600,
        color: c.color,
        background: c.bg,
        whiteSpace: "nowrap",
      }}
    >
      {spinning && (
        <span
          style={{
            width: 7,
            height: 7,
            borderRadius: "50%",
            background: c.color,
            animation: "pulse 1.2s ease-in-out infinite",
          }}
        />
      )}
      {c.label}
    </span>
  );
}
