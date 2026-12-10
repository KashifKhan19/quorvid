import { useCallback, useEffect, useRef, useState } from "react";
import { api, clearToken, isLoggedIn, setAuthLostHandler } from "./api";
import LoginScreen from "./pages/LoginScreen";
import OverviewPage from "./pages/OverviewPage";
import UsersPage from "./pages/UsersPage";
import MoneyPage from "./pages/MoneyPage";
import ModerationPage from "./pages/ModerationPage";
import PricingPage from "./pages/PricingPage";
import AuditPage from "./pages/AuditPage";

const TABS = [
  { key: "overview", label: "Overview" },
  { key: "users", label: "Users" },
  { key: "money", label: "Payments" },
  { key: "content", label: "Content" },
  { key: "pricing", label: "Pricing" },
  { key: "audit", label: "Activity log" },
];
const IDLE_MS = 15 * 60 * 1000; // sign out after 15 quiet minutes (the server enforces 20)

export default function App() {
  const [loggedIn, setLoggedIn] = useState(isLoggedIn());
  const [notice, setNotice] = useState("");
  const [tab, setTab] = useState("overview");
  const [selectedUser, setSelectedUser] = useState(null);
  const [session, setSession] = useState(null);
  const idle = useRef(null);

  const signOut = useCallback((message = "") => {
    clearToken();
    setSession(null);
    setNotice(message);
    setLoggedIn(false);
  }, []);

  useEffect(() => { setAuthLostHandler(() => signOut("You were signed out (session ended).")); }, [signOut]);

  useEffect(() => {
    if (!loggedIn) return undefined;
    api.session().then(setSession).catch(() => {});
    const reset = () => {
      clearTimeout(idle.current);
      idle.current = setTimeout(() => { api.logout().catch(() => {}); signOut("Signed out after 15 minutes without activity."); }, IDLE_MS);
    };
    const events = ["mousemove", "keydown", "click", "scroll"];
    events.forEach((e) => window.addEventListener(e, reset, { passive: true }));
    reset();
    return () => { clearTimeout(idle.current); events.forEach((e) => window.removeEventListener(e, reset)); };
  }, [loggedIn, signOut]);

  if (!loggedIn) return <LoginScreen notice={notice} onLoggedIn={() => { setNotice(""); setLoggedIn(true); }} />;

  const mediaBase = session?.media_base || "";
  const openUser = (id) => { setSelectedUser(id); setTab("users"); };
  const go = (key) => { setSelectedUser(null); setTab(key); };

  return (
    <div style={{ minHeight: "100%", display: "flex", flexDirection: "column" }}>
      <header className="app-header">
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <div style={{ width: 28, height: 28, borderRadius: 8, background: "var(--accent-gradient)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 14 }}>Q</div>
          <div style={{ fontSize: 15, fontWeight: 700, letterSpacing: "-0.02em" }}>Quorvid Admin</div>
          {session?.paddle_environment === "sandbox" && <span className="pill pill-neutral" title="Payments are in test mode">test payments</span>}
        </div>
        <nav className="app-nav">
          {TABS.map((t) => (
            <button key={t.key} onClick={() => go(t.key)} className={`nav-btn${tab === t.key ? " active" : ""}`}>{t.label}</button>
          ))}
        </nav>
        <div className="header-right">
          <button className="btn" onClick={() => { api.logout().catch(() => {}); signOut("Signed out."); }}>Sign out</button>
        </div>
      </header>

      <main className="app-main">
        <div key={tab + (selectedUser || "")} className="tab-panel">
          {tab === "overview" && <OverviewPage openUser={openUser} />}
          {tab === "users" && <UsersPage selectedId={selectedUser} setSelectedId={setSelectedUser} mediaBase={mediaBase} />}
          {tab === "money" && <MoneyPage openUser={openUser} />}
          {tab === "content" && <ModerationPage openUser={openUser} mediaBase={mediaBase} />}
          {tab === "pricing" && <PricingPage />}
          {tab === "audit" && <AuditPage />}
        </div>
      </main>
    </div>
  );
}
