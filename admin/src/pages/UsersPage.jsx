import { useEffect, useState } from "react";
import { api } from "../api";
import { ErrorBox, Field, Modal, Pill, Section, Stat, ago, day, featureName, num, usd, when } from "../ui";

const SORTS = [
  { v: "created", l: "Newest" }, { v: "spent", l: "Most credits spent" }, { v: "paid", l: "Paid the most" },
  { v: "profit", l: "Most profitable" }, { v: "active", l: "Recently active" }, { v: "balance", l: "Biggest balance" }, { v: "jobs", l: "Most jobs" },
];

export default function UsersPage({ selectedId, setSelectedId, mediaBase }) {
  if (selectedId) return <UserDetail id={selectedId} back={() => setSelectedId(null)} mediaBase={mediaBase} />;
  return <UserList open={setSelectedId} />;
}

function UserList({ open }) {
  const [q, setQ] = useState("");
  const [sort, setSort] = useState("created");
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    const t = setTimeout(() => {
      api.users(q, sort).then(setData).catch((e) => setError(e.message));
    }, 250);
    return () => clearTimeout(t);
  }, [q, sort]);

  return (
    <div>
      <div style={{ display: "flex", gap: 12, alignItems: "center", marginBottom: 16, flexWrap: "wrap" }}>
        <h2>Users</h2>
        <span style={{ color: "var(--text-faint)", fontSize: 13 }}>{data ? `${data.total} customer${data.total === 1 ? "" : "s"}` : ""}</span>
        <div style={{ marginLeft: "auto", display: "flex", gap: 10 }}>
          <input placeholder="Search email, name or ID" value={q} onChange={(e) => setQ(e.target.value)} style={{ width: 260 }} />
          <select value={sort} onChange={(e) => setSort(e.target.value)}>
            {SORTS.map((s) => <option key={s.v} value={s.v}>{s.l}</option>)}
          </select>
        </div>
      </div>
      {error && <ErrorBox message={error} />}
      <div className="card table-wrap" style={{ padding: 6 }}>
        <table>
          <thead>
            <tr>
              <th>Customer</th><th>Joined</th><th>Last active</th>
              <th style={{ textAlign: "right" }}>Balance</th><th style={{ textAlign: "right" }}>Credits spent</th><th style={{ textAlign: "right" }}>Jobs</th>
              <th style={{ textAlign: "right" }}>Paid us</th><th style={{ textAlign: "right" }}>Est. profit</th>
            </tr>
          </thead>
          <tbody>
            {data && data.users.length === 0 && <tr><td colSpan={8} style={{ color: "var(--text-faint)" }}>No customers found.</td></tr>}
            {data && data.users.map((u) => (
              <tr key={u.id} onClick={() => open(u.id)} style={{ cursor: "pointer" }}>
                <td>
                  <div style={{ fontWeight: 600 }}>{u.email} {u.disabled && <Pill tone="danger">suspended</Pill>}</div>
                  <div style={{ fontSize: 12, color: "var(--text-faint)" }}>{u.name}</div>
                </td>
                <td style={{ color: "var(--text-dim)" }}>{day(u.created_at)}</td>
                <td style={{ color: "var(--text-dim)" }}>{ago(u.last_activity)}</td>
                <td style={{ textAlign: "right" }}>{num(u.credit_balance)}</td>
                <td style={{ textAlign: "right" }}>{num(u.spent)}</td>
                <td style={{ textAlign: "right" }}>{num(u.jobs)}</td>
                <td style={{ textAlign: "right" }}>{u.paid_cents ? usd(u.paid_cents) : <span style={{ color: "var(--text-faint)" }}>free user</span>}</td>
                <td style={{ textAlign: "right", fontWeight: 650, color: u.est_profit_cents > 0 ? "var(--success)" : u.est_profit_cents < 0 ? "var(--danger)" : "var(--text-faint)" }}>{usd(u.est_profit_cents)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function UserDetail({ id, back, mediaBase }) {
  const [d, setD] = useState(null);
  const [error, setError] = useState(null);
  const [modal, setModal] = useState(null); // "credits" | "suspend" | "erase"
  const [notice, setNotice] = useState(null);

  function load() {
    api.user(id).then(setD).catch((e) => setError(e.message));
  }
  useEffect(load, [id]);

  if (error) return <div><button className="btn" onClick={back}>&larr; Back</button><div style={{ height: 12 }} /><ErrorBox message={error} /></div>;
  if (!d) return <p style={{ color: "var(--text-faint)" }}>Loading...</p>;
  const { user, stats } = d;

  async function refund(p) {
    if (!window.confirm(`Refund ${usd(p.price_cents)} for this purchase and take back the credits that are still unspent?`)) return;
    try {
      const r = await api.refund(p.id);
      setNotice(r.message || "Refund requested.");
      load();
    } catch (e) { setNotice(`Refund failed: ${e.message}`); }
  }

  return (
    <div>
      <button className="btn" onClick={back} style={{ marginBottom: 16 }}>&larr; All users</button>
      <div style={{ display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap", marginBottom: 18 }}>
        {user.picture && <img src={user.picture} alt="" referrerPolicy="no-referrer" style={{ width: 48, height: 48, borderRadius: 24 }} />}
        <div>
          <h2 style={{ display: "flex", gap: 10, alignItems: "center" }}>{user.email} {user.disabled && <Pill tone="danger">suspended</Pill>}</h2>
          <div style={{ color: "var(--text-faint)", fontSize: 13 }}>{user.name} · joined {day(user.created_at)} · ID {user.id.slice(0, 8)}…</div>
        </div>
        <div style={{ marginLeft: "auto", display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button className="btn" onClick={() => setModal("credits")}>Add / remove credits</button>
          <button className="btn" onClick={() => setModal("suspend")}>{user.disabled ? "Unsuspend" : "Suspend"}</button>
          <button className="btn btn-danger" onClick={() => setModal("erase")}>Delete account…</button>
        </div>
      </div>
      {notice && <div className="card" style={{ marginBottom: 16, fontSize: 13.5 }}>{notice}</div>}

      <div className="grid-4" style={{ marginBottom: 24 }}>
        <Stat label="Credit balance" value={num(user.credit_balance)} sub={`${num(stats.credits_spent)} spent · ${num(stats.credits_refunded)} returned (failed jobs)`} />
        <Stat label="Paid us" value={usd(stats.paid_cents)} sub={`fees ~${usd(stats.est_fees_cents)}`} />
        <Stat label="Est. cost of their usage" value={usd(stats.est_cost_cents)} sub={`${num(stats.free_credits_received)} free credits received`} />
        <Stat label="Est. profit from them" value={usd(stats.est_profit_cents)} tone={stats.est_profit_cents >= 0 ? "good" : "bad"} sub={`${num(stats.job_count)} jobs`} />
      </div>

      <div className="grid-2" style={{ marginBottom: 8 }}>
        <Section title="What they spend credits on">
          <div className="card table-wrap">
            <table>
              <thead><tr><th>Feature</th><th style={{ textAlign: "right" }}>Credits</th><th style={{ textAlign: "right" }}>Est. cost</th></tr></thead>
              <tbody>
                {d.spend_by_feature.length === 0 && <tr><td colSpan={3} style={{ color: "var(--text-faint)" }}>Nothing yet.</td></tr>}
                {d.spend_by_feature.map((f) => <tr key={f.feature}><td>{featureName(f.feature)}</td><td style={{ textAlign: "right" }}>{num(f.credits)}</td><td style={{ textAlign: "right" }}>{usd(f.est_cost_cents)}</td></tr>)}
              </tbody>
            </table>
          </div>
        </Section>
        <Section title="Purchases">
          <div className="card table-wrap">
            <table>
              <thead><tr><th>Date</th><th style={{ textAlign: "right" }}>Credits</th><th style={{ textAlign: "right" }}>Price</th><th>Status</th><th /></tr></thead>
              <tbody>
                {d.purchases.length === 0 && <tr><td colSpan={5} style={{ color: "var(--text-faint)" }}>No purchases.</td></tr>}
                {d.purchases.map((p) => (
                  <tr key={p.id}>
                    <td>{day(p.created_at)}</td><td style={{ textAlign: "right" }}>{num(p.credits)}</td><td style={{ textAlign: "right" }}>{usd(p.price_cents)}</td>
                    <td><Pill tone={p.status === "completed" ? "success" : p.status === "refunded" ? "danger" : "neutral"}>{p.status}</Pill></td>
                    <td>{p.status === "completed" && <button className="btn" onClick={() => refund(p)}>Refund</button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      </div>

      <Section title="Latest videos and files" hint={`${d.jobs.length} shown`}>
        <div className="card table-wrap">
          <table>
            <thead><tr><th>When</th><th>Type</th><th>Title / topic</th><th>Status</th><th style={{ textAlign: "right" }}>Credits</th><th /></tr></thead>
            <tbody>
              {d.jobs.length === 0 && <tr><td colSpan={6} style={{ color: "var(--text-faint)" }}>Nothing yet.</td></tr>}
              {d.jobs.map((j) => (
                <tr key={j.id}>
                  <td style={{ whiteSpace: "nowrap" }}>{when(j.created_at)}</td>
                  <td>{j.category}</td>
                  <td style={{ maxWidth: 320, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{j.title}</td>
                  <td><Pill tone={j.status === "completed" ? "success" : j.status === "failed" ? "danger" : "neutral"}>{j.status}</Pill></td>
                  <td style={{ textAlign: "right" }}>{j.credits_charged}</td>
                  <td>{j.output_url && <a href={mediaBase + j.output_url} target="_blank" rel="noreferrer noopener" style={{ color: "var(--accent-hover)" }}>open</a>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <div className="grid-2">
        <Section title="Credit history" hint="latest 100">
          <div className="card table-wrap" style={{ maxHeight: 340, overflowY: "auto" }}>
            <table>
              <thead><tr><th>When</th><th>What</th><th style={{ textAlign: "right" }}>Change</th><th style={{ textAlign: "right" }}>Balance</th></tr></thead>
              <tbody>
                {d.transactions.map((t) => (
                  <tr key={t.id}>
                    <td style={{ whiteSpace: "nowrap" }}>{when(t.created_at)}</td>
                    <td>{t.reason === "spend" ? featureName(t.reference) : featureName(t.reason)}</td>
                    <td style={{ textAlign: "right", color: t.delta >= 0 ? "var(--success)" : "var(--text)" }}>{t.delta > 0 ? "+" : ""}{t.delta}</td>
                    <td style={{ textAlign: "right", color: "var(--text-faint)" }}>{t.balance_after}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
        <Section title="Assistant API keys" hint="keys they created for Claude etc.">
          <div className="card table-wrap">
            <table>
              <thead><tr><th>Name</th><th>Key</th><th style={{ textAlign: "right" }}>Daily limit</th><th>Last used</th><th /></tr></thead>
              <tbody>
                {d.api_keys.length === 0 && <tr><td colSpan={5} style={{ color: "var(--text-faint)" }}>None.</td></tr>}
                {d.api_keys.map((k) => (
                  <tr key={k.id}><td>{k.name}</td><td style={{ fontFamily: "monospace" }}>{k.prefix}…</td><td style={{ textAlign: "right" }}>{k.daily_limit}</td><td>{ago(k.last_used_at)}</td><td>{k.revoked_at && <Pill tone="danger">revoked</Pill>}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      </div>

      {modal === "credits" && <CreditsModal user={user} onClose={() => setModal(null)} onDone={(m) => { setModal(null); setNotice(m); load(); }} />}
      {modal === "suspend" && <SuspendModal user={user} onClose={() => setModal(null)} onDone={(m) => { setModal(null); setNotice(m); load(); }} />}
      {modal === "erase" && <EraseModal user={user} stats={stats} onClose={() => setModal(null)} onDone={back} />}
    </div>
  );
}

function CreditsModal({ user, onClose, onDone }) {
  const [amount, setAmount] = useState("");
  const [mode, setMode] = useState("add");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const n = parseInt(amount, 10);
  const ok = n > 0 && reason.trim().length >= 3;

  async function go() {
    setBusy(true); setError(null);
    try {
      const r = await api.credits(user.id, mode === "add" ? n : -n, reason.trim());
      onDone(`Done. New balance: ${num(r.balance)} credits.`);
    } catch (e) { setError(e.message); setBusy(false); }
  }
  return (
    <Modal title={`Credits for ${user.email}`} onClose={onClose}>
      <div className="app-nav" style={{ marginBottom: 14, width: "fit-content" }}>
        <button className={`nav-btn${mode === "add" ? " active" : ""}`} onClick={() => setMode("add")}>Add</button>
        <button className={`nav-btn${mode === "remove" ? " active" : ""}`} onClick={() => setMode("remove")}>Remove</button>
      </div>
      <Field label="Credits" hint={`Current balance: ${num(user.credit_balance)}`}><input value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, ""))} inputMode="numeric" style={{ width: "100%" }} autoFocus /></Field>
      <Field label="Reason (saved in the audit log)"><input value={reason} onChange={(e) => setReason(e.target.value)} style={{ width: "100%" }} placeholder="e.g. goodwill after a failed video" /></Field>
      {error && <div style={{ color: "var(--danger)", fontSize: 13, marginBottom: 12 }}>{error}</div>}
      <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
        <button className="btn" onClick={onClose}>Cancel</button>
        <button className="btn btn-primary" disabled={!ok || busy} onClick={go}>{mode === "add" ? "Add credits" : "Remove credits"}</button>
      </div>
    </Modal>
  );
}

function SuspendModal({ user, onClose, onDone }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const suspend = !user.disabled;
  async function go() {
    setBusy(true);
    try { await api.suspend(user.id, suspend, reason); onDone(suspend ? "Account suspended: they can no longer sign in or use the app." : "Account is active again."); }
    catch { setBusy(false); }
  }
  return (
    <Modal title={suspend ? `Suspend ${user.email}?` : `Unsuspend ${user.email}?`} onClose={onClose}>
      <p style={{ fontSize: 13.5, color: "var(--text-dim)", marginBottom: 14 }}>
        {suspend ? "They are signed out and cannot use Quorvid (including their assistant keys) until you unsuspend. Nothing is deleted." : "They can sign in and use Quorvid again."}
      </p>
      <Field label="Reason (saved in the audit log)"><input value={reason} onChange={(e) => setReason(e.target.value)} style={{ width: "100%" }} /></Field>
      <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
        <button className="btn" onClick={onClose}>Cancel</button>
        <button className={`btn ${suspend ? "btn-danger" : "btn-primary"}`} disabled={busy} onClick={go}>{suspend ? "Suspend" : "Unsuspend"}</button>
      </div>
    </Modal>
  );
}

function EraseModal({ user, stats, onClose, onDone }) {
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function go() {
    setBusy(true); setError(null);
    try { await api.erase(user.id, typed); onDone(); } catch (e) { setError(e.message); setBusy(false); }
  }
  return (
    <Modal title="Delete this account for good?" onClose={onClose}>
      <p style={{ fontSize: 13.5, color: "var(--text-dim)", marginBottom: 10 }}>
        This permanently deletes <b style={{ color: "var(--text)" }}>{user.email}</b>, all {num(stats.job_count)} of their videos and files, brand kits, recipes and assistant keys. <b style={{ color: "var(--danger)" }}>It cannot be undone.</b>
      </p>
      <p style={{ fontSize: 12.5, color: "var(--text-faint)", marginBottom: 14 }}>
        Kept on purpose: payment records and the credit ledger (they contain only a random ID, no name or email), as the privacy policy says. Paddle keeps its own billing record of the customer.
      </p>
      <Field label={`Type their email to confirm: ${user.email}`}><input value={typed} onChange={(e) => setTyped(e.target.value)} style={{ width: "100%" }} autoFocus /></Field>
      {error && <div style={{ color: "var(--danger)", fontSize: 13, marginBottom: 12 }}>{error}</div>}
      <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
        <button className="btn" onClick={onClose}>Cancel</button>
        <button className="btn btn-danger" disabled={busy || typed.trim().toLowerCase() !== user.email.toLowerCase()} onClick={go}>Delete everything</button>
      </div>
    </Modal>
  );
}
