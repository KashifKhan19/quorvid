import { useState } from "react";
import { clearGoogleCookies, getChoice, loadAnalytics, saveChoice } from "../lib/analytics";
import { LEGAL_LINKS } from "../lib/site";

export default function ConsentBanner() {
  const [visible, setVisible] = useState(() => getChoice() === null);
  if (!visible) return null;

  function accept() {
    saveChoice("granted");
    loadAnalytics();
    setVisible(false);
  }

  function decline() {
    const wasOn = getChoice() === "granted" || !!window.__qvGA;
    saveChoice("denied");
    setVisible(false);
    if (wasOn) { clearGoogleCookies(); window.location.reload(); }
  }

  return (
    <div
      role="dialog"
      aria-label="Cookie choice"
      style={{
        position: "fixed", left: 16, right: 16, bottom: 16, zIndex: 9999, maxWidth: 560, margin: "0 auto",
        padding: "14px 16px", background: "var(--bg-card, #161a26)", color: "var(--text, #e8eaf2)",
        border: "1px solid var(--border, #333a52)", borderRadius: 12, boxShadow: "0 12px 32px rgba(0,0,0,0.4)", fontSize: 13.5, lineHeight: 1.5,
      }}
    >
      <div style={{ marginBottom: 10 }}>
        May we use Google Analytics cookies to see how the app is used? Nothing is sent to Google unless you accept.{" "}
        <a href={LEGAL_LINKS.privacy} target="_blank" rel="noopener noreferrer" style={{ color: "var(--accent, #a99bff)" }}>Privacy Policy</a>
      </div>
      <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
        <button className="btn" onClick={decline}>Decline</button>
        <button className="btn btn-primary" onClick={accept}>Accept</button>
      </div>
    </div>
  );
}
