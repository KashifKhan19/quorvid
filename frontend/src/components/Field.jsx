export default function Field({ label, hint, children }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <label style={{ fontSize: 12.5, fontWeight: 600, color: "var(--text-dim)" }}>{label}</label>
      {children}
      {hint && <div style={{ fontSize: 11, color: "var(--text-faint)" }}>{hint}</div>}
    </div>
  );
}
