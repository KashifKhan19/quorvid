import { useEffect, useState } from "react";
import { api } from "../api";
import { ErrorBox, Pill, when } from "../ui";

const LABELS = {
  login_ok: ["Signed in", "success"], login_failed: ["Wrong sign-in attempt", "danger"], login_locked: ["Sign-in LOCKED after wrong attempts", "danger"],
  login_blocked_locked: ["Sign-in attempt while locked", "danger"], logout: ["Signed out", "neutral"],
  credits: ["Credits changed", "neutral"], suspend: ["Account suspended", "danger"], unsuspend: ["Account unsuspended", "neutral"],
  erase_user: ["Account deleted", "danger"], remove_content: ["Content removed", "danger"], refund: ["Refund", "neutral"],
  price_change: ["Price changed", "neutral"], package_create: ["Package created", "neutral"], package_update: ["Package edited", "neutral"],
  config_change: ["Settings changed", "neutral"], finance_settings: ["Fixed costs changed", "neutral"],
};

export default function AuditPage() {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => { api.audit().then(setRows).catch((e) => setError(e.message)); }, []);
  if (error) return <ErrorBox message={error} />;
  if (!rows) return <p style={{ color: "var(--text-faint)" }}>Loading...</p>;
  return (
    <div>
      <h2 style={{ marginBottom: 6 }}>Activity log</h2>
      <p style={{ color: "var(--text-dim)", fontSize: 13, marginBottom: 18 }}>Every sign-in attempt and every change made here. It cannot be edited or cleared from the panel. If you see a sign-in you do not recognise, tell Claude straight away.</p>
      <div className="card table-wrap" style={{ padding: 6 }}>
        <table>
          <thead><tr><th>When</th><th>What</th><th>Who / what it was about</th><th>Details</th><th>From</th></tr></thead>
          <tbody>
            {rows.map((r) => {
              const [label, tone] = LABELS[r.action] || [r.action, "neutral"];
              return (
                <tr key={r.id}>
                  <td style={{ whiteSpace: "nowrap" }}>{when(r.at)}</td>
                  <td><Pill tone={tone}>{label}</Pill></td>
                  <td>{r.target}</td>
                  <td style={{ color: "var(--text-dim)" }}>{r.detail}</td>
                  <td style={{ color: "var(--text-faint)", fontFamily: "monospace", fontSize: 12 }}>{r.ip}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
