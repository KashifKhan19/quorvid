import { useEffect, useState } from "react";
import { api } from "../api";
import { ErrorBox, Pill, Stat, usd, num, when } from "../ui";

export default function MoneyPage({ openUser }) {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(null);

  function load() { api.purchases().then(setRows).catch((e) => setError(e.message)); }
  useEffect(load, []);

  async function refund(p) {
    if (!window.confirm(`Refund ${usd(p.price_cents)} to ${p.email} and take back the credits that are still unspent?\n\nThis cannot be undone.`)) return;
    setBusy(p.id); setNotice(null);
    try {
      const r = await api.refund(p.id);
      setNotice(r.message || `Refunded ${usd(r.refunded_cents ?? p.price_cents)}.`);
      load();
    } catch (e) { setNotice(`Refund failed: ${e.message}`); } finally { setBusy(null); }
  }

  if (error) return <ErrorBox message={error} />;
  if (!rows) return <p style={{ color: "var(--text-faint)" }}>Loading...</p>;
  const done = rows.filter((r) => r.status === "completed");
  const gross = done.reduce((s, r) => s + r.price_cents, 0);
  const fees = done.reduce((s, r) => s + r.est_fee_cents, 0);

  return (
    <div>
      <h2 style={{ marginBottom: 16 }}>Payments</h2>
      <div className="grid-4" style={{ marginBottom: 20 }}>
        <Stat label="Completed sales" value={num(done.length)} />
        <Stat label="Gross" value={usd(gross)} />
        <Stat label="Paddle fees (est.)" value={usd(fees)} />
        <Stat label="Net before costs" value={usd(gross - fees)} tone="good" />
      </div>
      {notice && <div className="card" style={{ marginBottom: 14, fontSize: 13.5 }}>{notice}</div>}
      <div className="card table-wrap" style={{ padding: 6 }}>
        <table>
          <thead><tr><th>Date</th><th>Customer</th><th style={{ textAlign: "right" }}>Credits</th><th style={{ textAlign: "right" }}>Price</th><th style={{ textAlign: "right" }}>Fee (est.)</th><th>Via</th><th>Status</th><th /></tr></thead>
          <tbody>
            {rows.length === 0 && <tr><td colSpan={8} style={{ color: "var(--text-faint)" }}>No purchases yet.</td></tr>}
            {rows.map((p) => (
              <tr key={p.id}>
                <td style={{ whiteSpace: "nowrap" }}>{when(p.created_at)}</td>
                <td><a style={{ cursor: "pointer", color: "var(--accent-hover)" }} onClick={() => openUser(p.user_id)}>{p.email}</a></td>
                <td style={{ textAlign: "right" }}>{num(p.credits)}</td>
                <td style={{ textAlign: "right" }}>{usd(p.price_cents)}</td>
                <td style={{ textAlign: "right", color: "var(--text-faint)" }}>{usd(p.est_fee_cents)}</td>
                <td style={{ color: "var(--text-dim)" }}>{p.provider}</td>
                <td><Pill tone={p.status === "completed" ? "success" : p.status === "refunded" ? "danger" : "neutral"}>{p.status}</Pill></td>
                <td>{p.status === "completed" && <button className="btn" disabled={busy === p.id} onClick={() => refund(p)}>Refund</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
