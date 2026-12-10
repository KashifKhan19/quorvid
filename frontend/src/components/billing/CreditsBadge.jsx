import Icon from "../Icon";

export default function CreditsBadge({ balance, freeLeft = 0, freePerDay = 0, onClick }) {
  return (
    <button className="chip-btn" onClick={onClick} title={freePerDay > 0 ? `${balance} credits + ${freeLeft} of ${freePerDay} free daily credits left today` : "Buy credits"} aria-label={`${balance} credits and ${freeLeft} free daily credits left`}>
      <span
        style={{
          width: 24, height: 24, borderRadius: "50%", background: "var(--accent-gradient)", color: "#fff",
          display: "flex", alignItems: "center", justifyContent: "center",
        }}
      >
        <Icon name="zap" size={13} stroke={2.4} />
      </span>
      {balance}
      <span className="hide-mobile" style={{ color: "var(--text-faint)", fontWeight: 500 }}>credits</span>
      {freePerDay > 0 && (
        <span style={{ color: freeLeft > 0 ? "var(--success)" : "var(--text-faint)", fontWeight: 600, fontSize: 12.5, whiteSpace: "nowrap" }}>
          +{freeLeft} free<span className="hide-mobile"> today</span>
        </span>
      )}
    </button>
  );
}
