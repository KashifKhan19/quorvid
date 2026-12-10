import { useEffect, useState } from "react";
import { api } from "../api";
import { ErrorBox, Field, Modal, Pill, when } from "../ui";

const STATUSES = ["", "completed", "failed", "queued", "rendering"];

function Preview({ job, mediaBase }) {
  const url = job.output_url ? mediaBase + job.output_url : null;
  if (!url) return <div style={{ height: 120, display: "flex", alignItems: "center", justifyContent: "center", color: "var(--text-faint)", fontSize: 12.5 }}>no file</div>;
  if (/\.(mp3|wav|m4a)$/i.test(url)) return <audio src={url} controls preload="none" style={{ width: "100%" }} />;
  if (/\.(png|jpe?g|webp)$/i.test(url)) return <img src={url} alt="" style={{ width: "100%", maxHeight: 220, objectFit: "contain", borderRadius: 8 }} />;
  const poster = job.thumbnail_url ? mediaBase + job.thumbnail_url : undefined;
  return <video src={url} poster={poster} controls preload="none" style={{ width: "100%", maxHeight: 240, borderRadius: 8, background: "#000" }} />;
}

export default function ModerationPage({ openUser, mediaBase }) {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [jobs, setJobs] = useState(null);
  const [error, setError] = useState(null);
  const [target, setTarget] = useState(null);

  function load() { api.jobs(q, status, "").then(setJobs).catch((e) => setError(e.message)); }
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [q, status]);

  return (
    <div>
      <div style={{ display: "flex", gap: 12, alignItems: "center", marginBottom: 6, flexWrap: "wrap" }}>
        <h2>Content</h2>
        <div style={{ marginLeft: "auto", display: "flex", gap: 10 }}>
          <input placeholder="Search text, topic or email" value={q} onChange={(e) => setQ(e.target.value)} style={{ width: 260 }} />
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            {STATUSES.map((s) => <option key={s} value={s}>{s || "Any status"}</option>)}
          </select>
        </div>
      </div>
      <p style={{ color: "var(--text-dim)", fontSize: 13, marginBottom: 18 }}>
        What customers have made, newest first. Remove anything that breaks the Terms: the file is deleted from the server too and the action is logged. Customers' videos are private to them, so only open what you need to.
      </p>
      {error && <ErrorBox message={error} />}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(290px, 1fr))", gap: 14 }}>
        {jobs && jobs.length === 0 && <p style={{ color: "var(--text-faint)" }}>Nothing found.</p>}
        {jobs && jobs.map((j) => (
          <div key={j.id} className="card" style={{ padding: 14, display: "flex", flexDirection: "column", gap: 10 }}>
            <Preview job={j} mediaBase={mediaBase} />
            <div style={{ fontWeight: 600, fontSize: 13.5, lineHeight: 1.35 }}>{j.title || <span style={{ color: "var(--text-faint)" }}>(no title)</span>}</div>
            <div style={{ fontSize: 12, color: "var(--text-dim)", maxHeight: 54, overflow: "hidden" }}>{j.text && j.text !== j.title ? j.text : ""}</div>
            <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap", fontSize: 12, color: "var(--text-faint)" }}>
              <Pill tone={j.status === "completed" ? "success" : j.status === "failed" ? "danger" : "neutral"}>{j.status}</Pill>
              <span>{j.category}</span><span>·</span><span>{when(j.created_at)}</span>
            </div>
            <div style={{ display: "flex", gap: 8, alignItems: "center", marginTop: "auto" }}>
              <a style={{ cursor: "pointer", color: "var(--accent-hover)", fontSize: 12.5, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} onClick={() => openUser(j.user_id)}>{j.email || "(deleted account)"}</a>
              <button className="btn btn-danger" style={{ marginLeft: "auto" }} onClick={() => setTarget(j)}>Remove</button>
            </div>
          </div>
        ))}
      </div>
      {target && <RemoveModal job={target} onClose={() => setTarget(null)} onDone={() => { setTarget(null); load(); }} />}
    </div>
  );
}

function RemoveModal({ job, onClose, onDone }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function go() {
    setBusy(true);
    try { await api.deleteJob(job.id, reason); onDone(); } catch (e) { setError(e.message); setBusy(false); }
  }
  return (
    <Modal title="Remove this content?" onClose={onClose}>
      <p style={{ fontSize: 13.5, color: "var(--text-dim)", marginBottom: 14 }}>The file and its record are deleted permanently from {job.email || "the account"}.</p>
      <Field label="Reason (saved in the audit log)"><input value={reason} onChange={(e) => setReason(e.target.value)} style={{ width: "100%" }} autoFocus placeholder="e.g. breaks the Terms: hateful content" /></Field>
      {error && <div style={{ color: "var(--danger)", fontSize: 13, marginBottom: 12 }}>{error}</div>}
      <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
        <button className="btn" onClick={onClose}>Cancel</button>
        <button className="btn btn-danger" disabled={busy || reason.trim().length < 3} onClick={go}>Remove permanently</button>
      </div>
    </Modal>
  );
}
