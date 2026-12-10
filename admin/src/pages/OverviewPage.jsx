import { useEffect, useState } from "react";
import { api } from "../api";
import { BarChart, ErrorBox, Section, Stat, featureName, num, usd } from "../ui";

const PERIODS = [{ d: 7, label: "7 days" }, { d: 30, label: "30 days" }, { d: 90, label: "90 days" }];

export default function OverviewPage({ openUser }) {
  const [days, setDays] = useState(30);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [fixed, setFixed] = useState("");
  const [saved, setSaved] = useState(false);

  function load() {
    setError(null);
    api.overview(days).then((d) => { setData(d); setFixed(((d.fixed_monthly_cost_cents || 0) / 100).toString()); }).catch((e) => setError(e.message));
  }
  useEffect(load, [days]);

  async function saveFixed() {
    const cents = Math.round(parseFloat(fixed || "0") * 100);
    if (!(cents >= 0)) return;
    await api.setFinance(cents);
    setSaved(true);
    setTimeout(() => setSaved(false), 1800);
    load();
  }

  if (error) return <ErrorBox message={error} />;
  if (!data) return <p style={{ color: "var(--text-faint)" }}>Loading...</p>;
  const m = data.money;
  const margin = m.net_cents > 0 ? Math.round((m.est_profit_cents / m.net_cents) * 100) : null;
  const failed = data.jobs.by_status.failed || 0;
  const failRate = data.jobs.total ? Math.round((failed / data.jobs.total) * 100) : 0;
  const costTotal = data.by_feature.reduce((s, f) => s + f.est_cost_cents, 0);

  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", gap: 14, marginBottom: 18, flexWrap: "wrap" }}>
        <h2>Overview</h2>
        <div className="app-nav" style={{ marginLeft: "auto" }}>
          {PERIODS.map((p) => (
            <button key={p.d} className={`nav-btn${days === p.d ? " active" : ""}`} onClick={() => setDays(p.d)}>{p.label}</button>
          ))}
        </div>
      </div>

      <div className="grid-4" style={{ marginBottom: 14 }}>
        <Stat big label={`Estimated profit (${days} d)`} value={usd(m.est_profit_cents)} tone={m.est_profit_cents >= 0 ? "good" : "bad"} sub={margin != null ? `${margin}% of net sales` : "no sales yet"} />
        <Stat big label="Gross sales" value={usd(m.gross_cents)} sub={`${m.sales_count} purchase${m.sales_count === 1 ? "" : "s"} · all time ${usd(m.all_time_gross_cents)}`} />
        <Stat label="Paddle fees (est.)" value={usd(m.paddle_fees_cents)} sub={`net after fees ${usd(m.net_cents)}`} />
        <Stat label="Refunds" value={usd(m.refunded_cents)} sub={`${m.refund_count} refunded`} tone={m.refund_count ? "bad" : undefined} />
      </div>
      <div className="grid-4" style={{ marginBottom: 28 }}>
        <Stat label="Provider costs (est.)" value={usd(m.est_provider_cost_cents)} sub="ElevenLabs, Stability, Replicate ..." />
        <Stat label="Fixed costs (period)" value={usd(m.fixed_costs_cents)} sub={`${usd(data.fixed_monthly_cost_cents)} / month`} />
        <Stat label="Customers" value={num(data.users.total)} sub={`${data.users.paying} paying · ${data.users.active_7d} active this week · ${data.users.new_in_period} new`} />
        <Stat label="Credits spent" value={num(data.credits.spent)} sub={`${num(data.credits.free_granted)} free credits given · ${num(data.users.credits_outstanding)} unspent in accounts`} />
      </div>

      <div className="grid-2" style={{ marginBottom: 28 }}>
        <Section title="Sales per day" hint="real money in">
          <div className="card"><BarChart labels={data.series.days} values={data.series.revenue_cents} format={(v) => usd(v)} color="#34d399" /></div>
        </Section>
        <Section title="Credits spent per day" hint="how much customers use the app">
          <div className="card"><BarChart labels={data.series.days} values={data.series.credits_spent} format={num} /></div>
        </Section>
        <Section title="New sign-ups per day">
          <div className="card"><BarChart labels={data.series.days} values={data.series.new_users} format={num} color="#ff5c9e" /></div>
        </Section>
        <Section title="Jobs started per day" hint={`${data.jobs.total} total · ${failRate}% failed`}>
          <div className="card"><BarChart labels={data.series.days} values={data.series.jobs} format={num} color="#fbbf24" /></div>
        </Section>
      </div>

      <Section title="Where the credits go" hint="estimated provider cost per feature">
        <div className="card table-wrap">
          <table>
            <thead><tr><th>Feature</th><th style={{ textAlign: "right" }}>Credits</th><th style={{ textAlign: "right" }}>Est. cost to us</th><th style={{ textAlign: "right" }}>Share of cost</th></tr></thead>
            <tbody>
              {data.by_feature.length === 0 && <tr><td colSpan={4} style={{ color: "var(--text-faint)" }}>No credits spent in this period.</td></tr>}
              {data.by_feature.map((f) => (
                <tr key={f.feature}>
                  <td>{featureName(f.feature)}</td>
                  <td style={{ textAlign: "right" }}>{num(f.credits)}</td>
                  <td style={{ textAlign: "right" }}>{usd(f.est_cost_cents)}</td>
                  <td style={{ textAlign: "right", color: "var(--text-faint)" }}>{costTotal ? Math.round((f.est_cost_cents / costTotal) * 100) : 0}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <Section title="Biggest users" hint="by credits spent in this period · click a row to open the customer">
        <div className="card table-wrap">
          <table>
            <thead><tr><th>Customer</th><th style={{ textAlign: "right" }}>Credits spent</th><th style={{ textAlign: "right" }}>Paid us</th><th style={{ textAlign: "right" }}>Est. cost</th><th style={{ textAlign: "right" }}>Est. profit</th></tr></thead>
            <tbody>
              {data.top_users.length === 0 && <tr><td colSpan={5} style={{ color: "var(--text-faint)" }}>Nothing yet.</td></tr>}
              {data.top_users.map((u) => (
                <tr key={u.user_id} onClick={() => openUser(u.user_id)} style={{ cursor: "pointer" }}>
                  <td>{u.email}</td>
                  <td style={{ textAlign: "right" }}>{num(u.credits_spent)}</td>
                  <td style={{ textAlign: "right" }}>{usd(u.paid_cents)}</td>
                  <td style={{ textAlign: "right" }}>{usd(u.est_cost_cents)}</td>
                  <td style={{ textAlign: "right", color: u.est_profit_cents >= 0 ? "var(--success)" : "var(--danger)", fontWeight: 650 }}>{usd(u.est_profit_cents)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <div className="grid-2">
        <Section title="Your fixed monthly costs" hint="server, ElevenLabs plan, domain ...">
          <div className="card" style={{ display: "flex", gap: 10, alignItems: "center" }}>
            <span style={{ color: "var(--text-dim)" }}>$</span>
            <input value={fixed} onChange={(e) => setFixed(e.target.value)} inputMode="decimal" style={{ width: 120 }} />
            <span style={{ color: "var(--text-dim)", fontSize: 13 }}>per month</span>
            <button className="btn btn-primary" onClick={saveFixed}>{saved ? "Saved" : "Save"}</button>
          </div>
        </Section>
        <Section title="Server" hint="storage on the server disk">
          <div className="card" style={{ fontSize: 13.5 }}>
            {data.health.disk_used_gb} GB used of {data.health.disk_total_gb} GB · <b>{data.health.disk_free_gb} GB free</b>
            <div style={{ height: 6, background: "var(--border-soft)", borderRadius: 4, marginTop: 10 }}>
              <div style={{ height: 6, borderRadius: 4, width: `${Math.min(100, (data.health.disk_used_gb / data.health.disk_total_gb) * 100)}%`, background: "var(--accent-gradient)" }} />
            </div>
          </div>
        </Section>
      </div>
      <p style={{ color: "var(--text-faint)", fontSize: 12.5, marginTop: 8 }}>{data.assumptions}</p>
    </div>
  );
}
