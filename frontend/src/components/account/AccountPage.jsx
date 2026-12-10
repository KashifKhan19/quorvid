import { useEffect, useState } from "react";
import { api } from "../../api";
import Card from "../Card";

export default function AccountPage({ user, onDeleted }) {
  const [summary, setSummary] = useState(null);
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [done, setDone] = useState(false);

  useEffect(() => {
    api.accountSummary().then(setSummary).catch(() => {});
  }, []);

  async function confirmDelete() {
    setBusy(true);
    setError(null);
    try {
      await api.deleteAccount(typed);
      setDone(true);
      setTimeout(onDeleted, 2500);
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }

  if (done) {
    return (
      <Card style={{ maxWidth: 560 }}>
        <h3 style={{ marginBottom: 8 }}>Your account has been deleted</h3>
        <p style={{ color: "var(--text-dim)", fontSize: 13.5 }}>Your videos, files and settings are gone. Thank you for trying Quorvid.</p>
      </Card>
    );
  }

  const matches = typed.trim().toLowerCase() === (user.email || "").toLowerCase();

  return (
    <div style={{ maxWidth: 640, display: "flex", flexDirection: "column", gap: 20 }}>
      <Card>
        <h3 style={{ fontSize: 15, marginBottom: 10 }}>Your account</h3>
        <div style={{ fontSize: 13.5, color: "var(--text-dim)", lineHeight: 1.7 }}>
          <div>Signed in as <strong style={{ color: "var(--text)" }}>{user.email}</strong></div>
          {summary && (
            <>
              <div>{summary.videos_and_files} video{summary.videos_and_files === 1 ? "" : "s"} and file{summary.videos_and_files === 1 ? "" : "s"} saved in your Library</div>
              <div>{summary.credit_balance} credits in your balance</div>
            </>
          )}
        </div>
        <p style={{ fontSize: 12.5, color: "var(--text-faint)", marginTop: 12 }}>
          Questions about your data? See our <a href="https://quorvid.com/privacy/" target="_blank" rel="noreferrer noopener" style={{ color: "var(--accent)" }}>Privacy Policy</a>.
        </p>
      </Card>

      <Card style={{ borderColor: "rgba(248,113,113,0.35)" }}>
        <h3 style={{ fontSize: 15, marginBottom: 8, color: "var(--danger)" }}>Delete my account</h3>
        <p style={{ fontSize: 13.5, color: "var(--text-dim)", lineHeight: 1.6, marginBottom: 12 }}>
          This permanently deletes your account and everything you made: all videos, images, audio and other files, brand kits, saved settings and assistant keys.
          <strong style={{ color: "var(--text)" }}> It cannot be undone.</strong>
        </p>
        <ul style={{ fontSize: 13, color: "var(--text-dim)", lineHeight: 1.7, paddingLeft: 18, marginBottom: 14 }}>
          <li>Any credits left in your balance are lost, and credits you have paid for are not refunded after you delete (ask for a refund first if you are still within 14 days and haven't used them).</li>
          <li>We keep only payment records, which hold no name or email, because the law requires it. Our payment provider keeps its own billing record.</li>
          <li>Copies in our backups disappear within about 30 days.</li>
        </ul>
        {summary?.running_jobs > 0 && (
          <p style={{ fontSize: 13, color: "var(--warning, #fbbf24)", marginBottom: 12 }}>
            {summary.running_jobs} of your videos is still being made. Wait for it to finish, then come back.
          </p>
        )}
        {!open ? (
          <button className="btn" style={{ borderColor: "rgba(248,113,113,0.5)", color: "var(--danger)" }} onClick={() => setOpen(true)} disabled={summary?.running_jobs > 0}>
            Delete my account…
          </button>
        ) : (
          <div>
            <label style={{ display: "block", fontSize: 12.5, fontWeight: 600, color: "var(--text-dim)", marginBottom: 6 }}>
              Type your email to confirm: {user.email}
            </label>
            <input
              value={typed} onChange={(e) => setTyped(e.target.value)} autoFocus autoComplete="off"
              style={{ width: "100%", padding: "9px 12px", borderRadius: 8, border: "1px solid var(--border)", background: "var(--bg-elevated)", color: "var(--text)", marginBottom: 12 }}
            />
            {error && <p style={{ color: "var(--danger)", fontSize: 13, marginBottom: 10 }}>{error}</p>}
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button className="btn" onClick={() => { setOpen(false); setTyped(""); setError(null); }}>Cancel</button>
              <button
                className="btn" disabled={!matches || busy} onClick={confirmDelete}
                style={{ background: "rgba(248,113,113,0.15)", borderColor: "rgba(248,113,113,0.5)", color: "var(--danger)" }}
              >
                {busy ? "Deleting…" : "Delete everything for good"}
              </button>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}
