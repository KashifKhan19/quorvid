export default function Card({ children, style, ...rest }) {
  return (
    <div
      style={{
        background: "linear-gradient(180deg, var(--bg-card) 0%, rgba(21, 26, 41, 0.92) 100%)",
        border: "1px solid var(--border-soft)",
        borderRadius: "var(--radius)",
        padding: 22,
        boxShadow: "var(--shadow-sm)",
        ...style,
      }}
      {...rest}
    >
      {children}
    </div>
  );
}
