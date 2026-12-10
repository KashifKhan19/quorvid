import { useState } from "react";
import { api, setToken } from "../api";

export default function LoginScreen({ onLoggedIn, notice }) {
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const r = await api.login(password, code.replace(/\s/g, ""));
      setToken(r.token);
      setPassword("");
      setCode("");
      onLoggedIn();
    } catch (err) {
      setError(
        err.status === 429 ? "Too many wrong attempts. Sign-in is locked for 30 minutes."
          : err.status === 404 ? "The admin is switched off on this server."
            : "Sign-in failed.",
      );
      setCode("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ minHeight: "100%", display: "flex", alignItems: "center", justifyContent: "center", padding: 24 }}>
      <form onSubmit={submit} className="card" style={{ width: 400, maxWidth: "100%", padding: 32 }} autoComplete="off">
        <div style={{ width: 46, height: 46, borderRadius: 13, background: "var(--accent-gradient)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 20, margin: "0 auto 14px" }}>🔐</div>
        <h1 style={{ fontSize: 20, textAlign: "center", marginBottom: 4 }}>Quorvid Admin</h1>
        <p style={{ color: "var(--text-dim)", fontSize: 13, textAlign: "center", marginBottom: 22 }}>Owner only</p>
        {notice && <div style={{ background: "var(--accent-soft)", borderRadius: 8, padding: "9px 12px", fontSize: 13, marginBottom: 14, color: "var(--text-dim)" }}>{notice}</div>}
        <label style={{ display: "block", fontSize: 12.5, fontWeight: 600, color: "var(--text-dim)", marginBottom: 6 }}>Password</label>
        <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoFocus required autoComplete="off" style={{ width: "100%", marginBottom: 14 }} />
        <label style={{ display: "block", fontSize: 12.5, fontWeight: 600, color: "var(--text-dim)", marginBottom: 6 }}>6-digit code from your authenticator app</label>
        <input
          value={code} onChange={(e) => setCode(e.target.value)} inputMode="numeric" pattern="[0-9 ]*" maxLength={7} required autoComplete="off"
          style={{ width: "100%", marginBottom: 18, letterSpacing: "0.3em", fontSize: 18, textAlign: "center" }}
        />
        {error && <div style={{ color: "var(--danger)", fontSize: 13, marginBottom: 14, textAlign: "center" }}>{error}</div>}
        <button className="btn btn-primary" type="submit" disabled={busy || !password || code.replace(/\s/g, "").length !== 6} style={{ width: "100%", padding: "11px 14px" }}>
          {busy ? "Checking..." : "Sign in"}
        </button>
      </form>
    </div>
  );
}
