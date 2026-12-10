import { useEffect, useState } from "react";
import { api } from "../../api";
import Card from "../Card";
import Field from "../Field";
import Icon from "../Icon";
import { SITE_URL } from "../../lib/site";

const btnPrimary = {
  padding: "11px 18px", borderRadius: 10, border: "none", background: "var(--accent-gradient)", color: "#fff",
  fontWeight: 650, fontSize: 14, boxShadow: "0 6px 20px rgba(124,92,255,0.28)",
};
const btnGhost = {
  padding: "8px 14px", borderRadius: 9, border: "1px solid var(--border)", background: "transparent", color: "var(--text-dim)",
  fontWeight: 600, fontSize: 13,
};
const codeBox = {
  margin: 0, padding: "14px 16px", borderRadius: 10, background: "var(--bg-elevated, #0e1119)", border: "1px solid var(--border-soft)",
  fontFamily: "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace", fontSize: 12.5, lineHeight: 1.6, color: "var(--text)",
  whiteSpace: "pre-wrap", wordBreak: "break-all",
};
const muted = { color: "var(--text-dim)", fontSize: 13.5, lineHeight: 1.6 };

function CopyButton({ text, label = "Copy" }) {
  const [done, setDone] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setDone(true);
      setTimeout(() => setDone(false), 1800);
    } catch {
      /* clipboard blocked -- the text is selectable in the box next to it */
    }
  }
  return <button type="button" onClick={copy} style={btnGhost}>{done ? "Copied" : label}</button>;
}

const fmtDate = (iso) => (iso ? new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }) : "never");

export default function ConnectPage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [name, setName] = useState("Claude");
  const [limit, setLimit] = useState(50);
  const [creating, setCreating] = useState(false);
  const [newKey, setNewKey] = useState(null); // the full key, shown once
  const [edits, setEdits] = useState({}); // key id -> limit being typed
  const [confirmRevoke, setConfirmRevoke] = useState(null);
  const [tab, setTab] = useState("desktop");

  const load = () => api.apiKeys().then(setData).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  async function create(e) {
    e.preventDefault();
    setError(null);
    setCreating(true);
    try {
      setNewKey(await api.createApiKey({ name: name.trim() || "Claude", daily_limit: Number(limit) || 50 }));
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setCreating(false);
    }
  }

  async function saveLimit(key) {
    setError(null);
    try {
      await api.updateApiKey(key.id, { daily_limit: Number(edits[key.id]) });
      setEdits((prev) => { const next = { ...prev }; delete next[key.id]; return next; });
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function revoke(key) {
    setError(null);
    try {
      await api.revokeApiKey(key.id);
      setConfirmRevoke(null);
      if (newKey?.id === key.id) setNewKey(null);
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  const shownKey = newKey?.key || "PASTE_YOUR_KEY_HERE";
  const origin = window.location.origin;
  const desktopConfig = JSON.stringify(
    { mcpServers: { quorvid: { command: "python", args: ["C:\\path\\to\\quorvid_mcp.py"], env: { QUORVID_API_KEY: shownKey, QUORVID_API_URL: origin } } } },
    null, 2,
  );
  const codeCommand = `claude mcp add quorvid --env QUORVID_API_KEY=${shownKey} --env QUORVID_API_URL=${origin} -- python /path/to/quorvid_mcp.py`;
  const serverUrl = `${SITE_URL}/downloads/quorvid_mcp.py`;
  const keys = data?.keys || [];
  const atMax = data && keys.length >= data.max_active;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20, maxWidth: 860 }}>
      <Card>
        <h3 style={{ fontSize: 16, marginBottom: 8 }}>Use Quorvid from Claude</h3>
        <p style={muted}>
          Connect an AI assistant such as Claude to your Quorvid account. Then you can just ask it, in plain words, to make a
          video, cut Shorts, dub a video or generate an image, and it uses your credits. It works through a personal key that
          only you control: you set a daily spending limit, and you can switch the key off at any time.
        </p>
        <ol style={{ ...muted, margin: "12px 0 0", paddingLeft: 20, display: "flex", flexDirection: "column", gap: 4 }}>
          <li>Create a key below and copy it.</li>
          <li>Download the small connector file and add it to your assistant (instructions below).</li>
          <li>Ask for a video.</li>
        </ol>
      </Card>

      {error && <div style={{ color: "var(--danger)", fontSize: 13.5 }}>{error}</div>}

      <Card>
        <h3 style={{ fontSize: 16, marginBottom: 14 }}>Your keys</h3>
        {newKey && (
          <div style={{ marginBottom: 18, padding: 16, borderRadius: 12, border: "1px solid var(--accent)", background: "rgba(124,92,255,0.08)" }}>
            <div style={{ fontWeight: 650, fontSize: 14, marginBottom: 6 }}>Your new key — copy it now</div>
            <p style={{ ...muted, margin: "0 0 10px" }}>
              This is the only time it is shown. Treat it like a password: anyone with it can spend up to its daily limit from your
              credits. If it ever leaks, revoke it here.
            </p>
            <div style={{ display: "flex", gap: 10, alignItems: "stretch", flexWrap: "wrap" }}>
              <pre style={{ ...codeBox, flex: 1, minWidth: 220 }}>{newKey.key}</pre>
              <CopyButton text={newKey.key} label="Copy key" />
            </div>
          </div>
        )}

        {!data && !error && <div style={muted}>Loading...</div>}
        {data && keys.length === 0 && <div style={{ ...muted, marginBottom: 14 }}>You don't have any keys yet.</div>}
        <div style={{ display: "flex", flexDirection: "column", gap: 10, marginBottom: 18 }}>
          {keys.map((k) => (
            <div key={k.id} style={{ padding: 14, borderRadius: 12, border: "1px solid var(--border-soft)", display: "flex", flexDirection: "column", gap: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                <div>
                  <div style={{ fontWeight: 650, fontSize: 14.5 }}>{k.name}</div>
                  <div style={{ ...muted, fontSize: 12.5 }}>
                    {k.prefix}… · created {fmtDate(k.created_at)} · last used {fmtDate(k.last_used_at)}
                  </div>
                </div>
                {confirmRevoke === k.id ? (
                  <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                    <span style={{ ...muted, fontSize: 13 }}>Switch it off for good?</span>
                    <button type="button" style={{ ...btnGhost, color: "var(--danger)", borderColor: "var(--danger)" }} onClick={() => revoke(k)}>Yes, revoke</button>
                    <button type="button" style={btnGhost} onClick={() => setConfirmRevoke(null)}>Cancel</button>
                  </div>
                ) : (
                  <button type="button" style={btnGhost} onClick={() => setConfirmRevoke(k.id)}>Revoke</button>
                )}
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", fontSize: 13.5, color: "var(--text-dim)" }}>
                <span>Spent today: <strong style={{ color: "var(--text)" }}>{k.spent_today}</strong> of</span>
                <input
                  type="number" min={1} max={10000} value={edits[k.id] ?? k.daily_limit}
                  onChange={(e) => setEdits({ ...edits, [k.id]: e.target.value })} style={{ width: 90 }} aria-label="Daily limit in credits"
                />
                <span>credits a day</span>
                {edits[k.id] !== undefined && Number(edits[k.id]) !== k.daily_limit && (
                  <button type="button" style={btnGhost} onClick={() => saveLimit(k)}>Save limit</button>
                )}
              </div>
            </div>
          ))}
        </div>

        <form onSubmit={create} style={{ display: "flex", gap: 12, alignItems: "flex-end", flexWrap: "wrap" }}>
          <Field label="Name"><input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} style={{ width: 200 }} /></Field>
          <Field label="Daily limit (credits)" hint="The most it can spend per day.">
            <input type="number" min={1} max={10000} value={limit} onChange={(e) => setLimit(e.target.value)} style={{ width: 130 }} />
          </Field>
          <button type="submit" disabled={creating || atMax} style={{ ...btnPrimary, opacity: creating || atMax ? 0.6 : 1 }}>
            {creating ? "Creating..." : "Create key"}
          </button>
        </form>
        {atMax && <div style={{ ...muted, marginTop: 10 }}>You have {data.max_active} keys, the maximum. Revoke one to create another.</div>}
      </Card>

      <Card>
        <h3 style={{ fontSize: 16, marginBottom: 12 }}>Connect your assistant</h3>
        <p style={{ ...muted, margin: "0 0 12px" }}>
          1. Install the connector's two helpers once: <code>pip install mcp httpx</code><br />
          2. Download the connector file: <a href={serverUrl} style={{ color: "var(--accent)", textDecoration: "underline" }}>quorvid_mcp.py</a> and save it somewhere permanent.<br />
          3. Add it to your assistant:
        </p>
        <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
          {[["desktop", "Claude Desktop"], ["code", "Claude Code"]].map(([k, label]) => (
            <button key={k} type="button" onClick={() => setTab(k)} style={{ ...btnGhost, ...(tab === k ? { background: "var(--bg-hover, rgba(255,255,255,0.06))", color: "var(--text)", borderColor: "var(--accent)" } : {}) }}>
              {label}
            </button>
          ))}
        </div>
        {tab === "desktop" ? (
          <>
            <p style={{ ...muted, margin: "0 0 8px" }}>
              In Claude Desktop open <strong style={{ color: "var(--text)" }}>Settings → Developer → Edit Config</strong>, add this, change the file path to where you
              saved the connector, then restart Claude Desktop:
            </p>
            <div style={{ display: "flex", gap: 10, alignItems: "flex-start", flexWrap: "wrap" }}>
              <pre style={{ ...codeBox, flex: 1, minWidth: 260 }}>{desktopConfig}</pre>
              <CopyButton text={desktopConfig} />
            </div>
          </>
        ) : (
          <>
            <p style={{ ...muted, margin: "0 0 8px" }}>Run this in your terminal (change the file path):</p>
            <div style={{ display: "flex", gap: 10, alignItems: "flex-start", flexWrap: "wrap" }}>
              <pre style={{ ...codeBox, flex: 1, minWidth: 260 }}>{codeCommand}</pre>
              <CopyButton text={codeCommand} />
            </div>
          </>
        )}
        {!newKey && <p style={{ ...muted, margin: "10px 0 0" }}>Create a key above and it will be filled in here for you.</p>}
        <p style={{ ...muted, margin: "10px 0 0" }}>
          Check it works: run <code>python quorvid_mcp.py --check</code> with the key set in <code>QUORVID_API_KEY</code>.
        </p>
      </Card>

      <Card>
        <h3 style={{ fontSize: 16, marginBottom: 10 }}>What to ask</h3>
        <ul style={{ ...muted, margin: 0, paddingLeft: 20, display: "flex", flexDirection: "column", gap: 4 }}>
          <li>“Make a 45-second vertical video about why the Moon is drifting away from Earth, standard voice.”</li>
          <li>“How much would a 3-minute premium-voice history video cost?”</li>
          <li>“Cut my last video into 3 Shorts and make a thumbnail for it.”</li>
          <li>“Translate that video into Urdu.”</li>
        </ul>
        <p style={{ ...muted, margin: "12px 0 0" }}>
          <Icon name="shield" size={14} /> Safety: a key can make things and read your library, but it cannot buy credits, delete anything, clone voices
          or create more keys, and it stops at its daily limit. The assistant is told to check prices first.
        </p>
      </Card>
    </div>
  );
}
