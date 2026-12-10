import { useEffect, useState } from "react";
import { api } from "../../api";
import Card from "../Card";

export default function ReferralPage() {
  const [info, setInfo] = useState(null);
  const [error, setError] = useState(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    api.referralInfo().then(setInfo).catch((e) => setError(e.message));
  }, []);

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(info.referral_link);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // clipboard API can be blocked (permissions, insecure context) -- the link
      // is still fully visible/selectable in the input below either way
    }
  }

  return (
    <div>
      <p style={{ color: "var(--text-dim)", fontSize: 13.5, marginBottom: 24 }}>
        Share your link. When someone signs up through it and makes their first purchase, you both win.
      </p>

      {error && (
        <div
          style={{
            background: "rgba(248,113,113,0.1)", color: "var(--danger)", borderRadius: 10,
            padding: "10px 14px", fontSize: 13, marginBottom: 16,
          }}
        >
          {error}
        </div>
      )}

      {!info ? (
        <p style={{ color: "var(--text-faint)" }}>Loading...</p>
      ) : (
        <>
          <Card style={{ marginBottom: 20 }}>
            <div style={{ fontSize: 12.5, fontWeight: 650, color: "var(--text-dim)", marginBottom: 10 }}>
              Your referral link
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <input
                readOnly
                value={info.referral_link}
                onFocus={(e) => e.target.select()}
                style={{ flex: 1, fontSize: 13, color: "var(--text-dim)" }}
              />
              <button
                onClick={copyLink}
                style={{
                  padding: "0 18px", borderRadius: 10, border: "none", background: "var(--accent-gradient)",
                  color: "#fff", fontWeight: 650, fontSize: 13.5, whiteSpace: "nowrap",
                }}
              >
                {copied ? "Copied!" : "Copy link"}
              </button>
            </div>
            {(info.reward_percent > 0 || info.discount_percent > 0) && (
              <p style={{ color: "var(--text-faint)", fontSize: 12, marginTop: 12 }}>
                {info.reward_percent > 0 && `You earn ${info.reward_percent}% of their first purchase back as credits. `}
                {info.discount_percent > 0 && `They get ${info.discount_percent}% off their first purchase.`}
              </p>
            )}
          </Card>

          <div className="grid-3" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 16 }}>
            <Stat icon="🙋" label="Signed up via your link" value={info.referred_signups} />
            <Stat icon="💳" label="Made a purchase" value={info.referred_purchases} />
            <Stat icon="✨" label="Credits earned from referrals" value={info.credits_earned} />
          </div>
        </>
      )}
    </div>
  );
}

function Stat({ icon, label, value }) {
  return (
    <Card style={{ textAlign: "center" }}>
      <div style={{ fontSize: 20, marginBottom: 8 }}>{icon}</div>
      <div style={{ fontSize: 26, fontWeight: 800, marginBottom: 4 }}>{value}</div>
      <div style={{ fontSize: 12, color: "var(--text-faint)" }}>{label}</div>
    </Card>
  );
}
