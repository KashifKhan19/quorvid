import { useEffect, useRef, useState } from "react";
import { api } from "../../api";
import Card from "../Card";
import Logo from "../Logo";
import { LEGAL_LINKS, SITE_URL } from "../../lib/site";

const TURNSTILE_SCRIPT_SRC = "https://challenges.cloudflare.com/turnstile/v0/api.js";

function useTurnstileScript(enabled) {
  const [ready, setReady] = useState(!!window.turnstile);
  useEffect(() => {
    if (!enabled || ready) return;
    const existing = document.querySelector(`script[src="${TURNSTILE_SCRIPT_SRC}"]`);
    if (existing) {
      existing.addEventListener("load", () => setReady(true), { once: true });
      return;
    }
    const script = document.createElement("script");
    script.src = TURNSTILE_SCRIPT_SRC;
    script.async = true;
    script.defer = true;
    script.onload = () => setReady(true);
    document.head.appendChild(script);
  }, [enabled, ready]);
  return ready;
}

export default function LoginPage({ authConfig, loginError }) {
  const turnstileEnabled = authConfig.turnstile_configured;
  const scriptReady = useTurnstileScript(turnstileEnabled);
  const widgetRef = useRef(null);
  const widgetId = useRef(null);
  const [verified, setVerified] = useState(!turnstileEnabled);
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState(
    loginError ? "That sign-in attempt didn't go through — please try again." : null
  );
  // Captured once at mount, same lazy-useState pattern as loginError elsewhere in this
  // app -- a referral link looks like `/?ref=CODE`; this rides through the OAuth
  // handshake (see routers/auth.py's google_login/google_callback) and is only ever
  // applied to a brand-new account, never an existing user signing back in.
  const [refCode] = useState(() => new URLSearchParams(window.location.search).get("ref"));

  useEffect(() => {
    if (!turnstileEnabled || !scriptReady || !widgetRef.current || widgetId.current) return;
    widgetId.current = window.turnstile.render(widgetRef.current, {
      sitekey: authConfig.turnstile_site_key,
      theme: "dark",
      callback: async (token) => {
        setVerifying(true);
        setError(null);
        try {
          await api.verifyTurnstile(token);
          setVerified(true);
        } catch {
          setError("Verification failed — please try the checkbox again.");
          setVerified(false);
        } finally {
          setVerifying(false);
        }
      },
      "expired-callback": () => setVerified(false),
      "error-callback": () => setError("Verification widget failed to load — please refresh the page."),
    });
  }, [turnstileEnabled, scriptReady, authConfig.turnstile_site_key]);

  return (
    <div
      style={{
        minHeight: "100%", display: "flex", alignItems: "center", justifyContent: "center", padding: 24,
      }}
    >
      <Card style={{ width: 420, maxWidth: "100%", textAlign: "center", padding: 36 }}>
        <div
          style={{
            width: 52, height: 52, borderRadius: 14, background: "var(--accent-gradient)",
            display: "flex", alignItems: "center", justifyContent: "center", fontSize: 24,
            margin: "0 auto 18px",
          }}
        >
          <Logo size={26} />
        </div>
        <h1 style={{ fontSize: 22, marginBottom: 6 }}>Quorvid</h1>
        <p style={{ color: "var(--text-dim)", fontSize: 14, marginBottom: 28 }}>
          Sign in to start creating AI-generated videos, voiceovers, and more.
        </p>

        {error && (
          <div
            style={{
              background: "rgba(248,113,113,0.1)", color: "var(--danger)", borderRadius: 10,
              padding: "10px 14px", fontSize: 13, marginBottom: 18, textAlign: "left",
            }}
          >
            {error}
          </div>
        )}

        {turnstileEnabled && (
          <div style={{ display: "flex", justifyContent: "center", marginBottom: 20 }}>
            <div ref={widgetRef} />
          </div>
        )}

        <button
          onClick={() => {
            window.location.href = api.googleLoginUrl(refCode);
          }}
          disabled={!verified || verifying}
          style={{
            width: "100%", display: "flex", alignItems: "center", justifyContent: "center", gap: 10,
            padding: "12px 16px", borderRadius: 10, border: "1px solid var(--border)",
            background: verified ? "#fff" : "var(--bg-elevated)", color: verified ? "#1f1f1f" : "var(--text-faint)",
            fontWeight: 650, fontSize: 14.5, opacity: verified ? 1 : 0.6,
            cursor: verified ? "pointer" : "not-allowed", transition: "opacity 0.15s ease",
          }}
        >
          <svg width="18" height="18" viewBox="0 0 48 48">
            <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.3 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.1 8 3l6-6C34.5 6 29.5 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.7-.4-3.5z" />
            <path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.6 15.9 18.9 13 24 13c3.1 0 5.8 1.1 8 3l6-6C34.5 6 29.5 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
            <path fill="#4CAF50" d="M24 44c5.2 0 10-2 13.6-5.2l-6.3-5.3C29.3 35.4 26.8 36 24 36c-5.3 0-9.7-3.3-11.3-8l-6.6 5.1C9.6 39.6 16.3 44 24 44z" />
            <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.3-2.3 4.3-4.2 5.7l6.3 5.3C40.9 36.5 44 30.8 44 24c0-1.3-.1-2.7-.4-3.5z" />
          </svg>
          {verifying ? "Verifying..." : "Sign in with Google"}
        </button>

        <p style={{ marginTop: 18, fontSize: 13.5 }}>
          <a href={`${SITE_URL}/how-it-works/`} target="_blank" rel="noopener noreferrer" style={linkStyle}>
            ▶ Watch the 1-minute demo
          </a>
        </p>

        <p style={{ color: "var(--text-faint)", fontSize: 11.5, marginTop: 22 }}>
          By continuing you agree to the{" "}
          <a href={LEGAL_LINKS.terms} target="_blank" rel="noopener noreferrer" style={linkStyle}>
            Terms of Service
          </a>{" "}
          and{" "}
          <a href={LEGAL_LINKS.privacy} target="_blank" rel="noopener noreferrer" style={linkStyle}>
            Privacy Policy
          </a>
          .
        </p>
        <p style={{ color: "var(--text-faint)", fontSize: 11.5, marginTop: 10, lineHeight: 1.6 }}>
          Pay-as-you-go credits from $4.99, no subscription, plus 10 free credits every day. Unused packs can be refunded within 14 days (
          <a href={LEGAL_LINKS.refund} target="_blank" rel="noopener noreferrer" style={linkStyle}>Refund Policy</a>
          ). Payments are processed by our payment provider, the Merchant of Record. Questions:{" "}
          <a href="mailto:support@quorvid.com" style={linkStyle}>support@quorvid.com</a>
        </p>
      </Card>
    </div>
  );
}

const linkStyle = { color: "var(--text-dim)", textDecoration: "underline" };
