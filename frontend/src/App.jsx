import { useEffect, useState } from "react";
import { api } from "./api";
import Logo from "./components/Logo";
import Icon from "./components/Icon";
import CapabilitiesBar from "./components/CapabilitiesBar";
import CreatePage from "./components/CreatePage";
import BatchPage from "./components/BatchPage";
import RepurposePage from "./components/RepurposePage";
import TranslatePage from "./components/TranslatePage";
import AudioPage from "./components/AudioPage";
import ImagePage from "./components/ImagePage";
import AvatarPage from "./components/AvatarPage";
import VoiceLibraryPage from "./components/VoiceLibraryPage";
import CloneVoicePage from "./components/CloneVoicePage";
import AudioToolsPage from "./components/AudioToolsPage";
import LibraryPage from "./components/LibraryPage";
import BrandKitsPage from "./components/BrandKitsPage";
import SlideshowPage from "./components/SlideshowPage";
import DashboardPage from "./components/DashboardPage";
import LipSyncPage from "./components/LipSyncPage";
import AiVideoPage from "./components/AiVideoPage";
import LoginPage from "./components/auth/LoginPage";
import UserMenu from "./components/auth/UserMenu";
import { LEGAL_LINKS } from "./lib/site";
import { trackScreen } from "./lib/analytics";
import BuyCreditsPage from "./components/billing/BuyCreditsPage";
import CreditsBadge from "./components/billing/CreditsBadge";
import ReferralPage from "./components/referral/ReferralPage";
import HelpPage from "./components/HelpPage";
import ConnectPage from "./components/connect/ConnectPage";
import AccountPage from "./components/account/AccountPage";

// Sidebar navigation, grouped by what the user is trying to do (replaces the old flat row
// of 15 pill tabs that wrapped across three lines).
const NAV_GROUPS = [
  { label: null, items: [{ key: "dashboard", label: "Dashboard", icon: "dashboard" }] },
  {
    label: "Create",
    items: [
      { key: "create", label: "Create video", icon: "sparkles" },
      { key: "slideshow", label: "Slideshow", icon: "slideshow" },
      { key: "batch", label: "Mass Produce", icon: "layers" },
      { key: "repurpose", label: "Shorts from Video", icon: "film" },
      { key: "translate", label: "Translate", icon: "translate" },
    ],
  },
  {
    label: "Studio",
    items: [
      { key: "image", label: "Image Generator", icon: "image" },
      { key: "ai-video", label: "AI Video", icon: "video" },
      { key: "avatar", label: "Avatar Video", icon: "user" },
      { key: "lipsync", label: "Lip Sync", icon: "smile" },
    ],
  },
  {
    label: "Audio",
    items: [
      { key: "audio", label: "Script to Audio", icon: "mic" },
      { key: "voice-library", label: "Voice Library", icon: "book" },
      { key: "clone-voice", label: "Clone Voice", icon: "waveform" },
      { key: "audio-tools", label: "Audio Tools", icon: "sliders" },
    ],
  },
  {
    label: "Manage",
    items: [
      { key: "brand-kits", label: "Brand Kits", icon: "palette" },
      { key: "library", label: "Library", icon: "folder" },
      { key: "help", label: "Help & guide", icon: "help" },
    ],
  },
];

const PAGE_META = {
  dashboard: ["Dashboard", "Your studio at a glance"],
  create: ["Create a video", "Turn a topic or your own script into a narrated, captioned video"],
  slideshow: ["Slideshow", "Drop in your photos and get a polished, music-backed video"],
  batch: ["Mass Produce", "Queue up to 50 videos from a list of topics or scripts"],
  repurpose: ["Shorts from Video", "Cut a long video into punchy, ready-to-post shorts"],
  translate: ["Translate", "Dub any video into another language"],
  audio: ["Script to Audio", "Natural narration from any script, no video needed"],
  image: ["Image Generator", "Create images from a prompt, one or in batches"],
  "ai-video": ["AI Video", "Turn a prompt or a picture into a realistic video clip"],
  avatar: ["Avatar Video", "A talking presenter that reads your script"],
  lipsync: ["Lip Sync", "Make a photo speak your script"],
  "voice-library": ["Voice Library", "Browse and preview studio-quality voices"],
  "clone-voice": ["Clone Voice", "Create a custom voice from a short sample"],
  "audio-tools": ["Audio Tools", "Sound effects, noise removal and voice changing"],
  "brand-kits": ["Brand Kits", "Save your logo, voice and style once, reuse everywhere"],
  library: ["Library", "Everything you've created, in one place"],
  help: ["Help & guide", "Learn what each tool does, and get answers fast"],
  credits: ["Buy Credits", "Top up and keep creating"],
  referral: ["Refer a Friend", "Share your link and earn credits"],
  connect: ["Connect to Claude", "Let an AI assistant make videos with your account"],
  account: ["Account & privacy", "Your data, and deleting your account"],
};

export default function App() {
  const [tab, setTabState] = useState("dashboard");
  const [navOpen, setNavOpen] = useState(false);
  const [animateImage, setAnimateImage] = useState(null); // { id, url, label } handed from Image Generator to AI Video
  const setTab = (key) => {
    setTabState(key);
    trackScreen(key);
    setNavOpen(false); // close the mobile drawer after choosing a destination
    window.scrollTo({ top: 0 });
  };
  const [capabilities, setCapabilities] = useState(null);
  const [authConfig, setAuthConfig] = useState(null);
  const [user, setUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  // Captured once at mount (lazy initializer), NOT recomputed from the URL on every
  // render -- the cleanup effect below strips the query param almost immediately,
  // so re-deriving this later would just see it already gone and never show the error.
  const [loginError] = useState(() => new URLSearchParams(window.location.search).get("login_error"));
  // Stripe redirects here after checkout with ?purchase=success|cancelled (see
  // services/billing.py's success_url/cancel_url) -- captured once the same way as
  // loginError, for the same reason (the cleanup effect below strips it almost
  // immediately, so re-deriving from the URL later would just see it already gone).
  const [purchaseStatus] = useState(() => new URLSearchParams(window.location.search).get("purchase"));

  // Lip Sync needs a GPU-backed setup that production doesn't have yet -- rather than show
  // customers a nav entry that leads to "unavailable", hide it until the server says it's on.
  const [lipsyncOn, setLipsyncOn] = useState(false);
  const NAV_FEATURE = { avatar: "avatar", "clone-voice": "voice_clone", lipsync: "lipsync" }; // nav key -> feature name


  useEffect(() => {
    api.capabilities().then(setCapabilities).catch(() => {});
    api.lipsyncConfigured().then((r) => setLipsyncOn(!!r.configured)).catch(() => {});
  }, []);

  // The sign-in check can fail transiently (server restarting, rate limit). Retry a few times, and if
  // it still fails show a retry screen -- NOT the app shell, which would look signed-out with every
  // call below it failing ("Couldn't load stats. Sign in to continue.").
  const [authError, setAuthError] = useState(false);
  const [authAttempt, setAuthAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    async function withRetry(fn, attempts = 3) {
      for (let i = 0; ; i += 1) {
        try {
          return await fn();
        } catch (e) {
          const transient = !e.status || e.status === 429 || e.status >= 500;
          if (!transient || i >= attempts - 1) throw e;
          await new Promise((r) => setTimeout(r, 700 * (i + 1)));
        }
      }
    }
    (async () => {
      try {
        const cfg = await withRetry(() => api.authConfig());
        if (cancelled) return;
        setAuthConfig(cfg);
        setAuthError(false);
        try {
          const me = await withRetry(() => api.me());
          if (!cancelled) setUser(me);
        } catch (e) {
          if (cancelled) return;
          if (e.status === 401 || !cfg.auth_configured) setUser(null); // genuinely not signed in
          else setAuthError(true); // couldn't tell -- don't pretend to be signed out
        }
      } catch {
        if (!cancelled) setAuthError(true);
      } finally {
        if (!cancelled) setAuthLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [authAttempt]);

  useEffect(() => {
    if (loginError) {
      const url = new URL(window.location.href);
      url.searchParams.delete("login_error");
      window.history.replaceState({}, "", url.toString());
    }
  }, [loginError]);

  useEffect(() => {
    if (purchaseStatus) {
      const url = new URL(window.location.href);
      url.searchParams.delete("purchase");
      window.history.replaceState({}, "", url.toString());
      setTab("credits");
      if (purchaseStatus === "success") {
        // The webhook that actually credits the account can land a moment after
        // Stripe redirects the browser back -- one retry after a short delay covers
        // the common case without the user needing to manually refresh.
        api.me().then(setUser).catch(() => {});
        const t = setTimeout(() => api.me().then(setUser).catch(() => {}), 2500);
        return () => clearTimeout(t);
      }
    }
  }, [purchaseStatus]);

  if (authLoading) {
    return null; // avoid a login-page flash while the very first /api/auth/* calls are in flight
  }

  if (authError) {
    return (
      <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", padding: 16 }}>
        <div style={{ textAlign: "center", maxWidth: 360 }}>
          <h2 style={{ marginBottom: 8 }}>Can't reach Quorvid right now</h2>
          <p style={{ color: "var(--text-dim)", fontSize: 14, marginBottom: 18 }}>
            Your connection or our server hiccuped. Your work is safe — please try again.
          </p>
          <button
            className="btn btn-primary"
            onClick={() => {
              setAuthLoading(true);
              setAuthAttempt((n) => n + 1);
            }}
          >
            Try again
          </button>
        </div>
      </div>
    );
  }

  if (authConfig?.auth_configured && !user) {
    return <LoginPage authConfig={authConfig} loginError={loginError} />;
  }

  const [pageTitle, pageSub] = PAGE_META[tab] || ["", ""];
  const showAccount = !!user && !!authConfig?.auth_configured;
  const accountItems = [
    { key: "credits", label: "Buy credits", icon: "card" },
    { key: "referral", label: "Refer a friend", icon: "gift" },
    { key: "connect", label: "Connect to Claude", icon: "plug" },
    { key: "account", label: "Account & privacy", icon: "shield" },
  ];

  const renderNavItem = (item) => (
    <button
      key={item.key}
      className={`nav-item${tab === item.key ? " active" : ""}`}
      onClick={() => setTab(item.key)}
      aria-current={tab === item.key ? "page" : undefined}
    >
      <Icon name={item.icon} size={18} />
      {item.label}
    </button>
  );

  return (
    <div className="shell">
      <aside className={`sidebar${navOpen ? " open" : ""}`} aria-label="Main navigation">
        <div className="sidebar-brand">
          <div className="brand-mark"><Logo size={19} /></div>
          <div>
            <div className="brand-name">Quorvid</div>
            <div className="brand-tag">AI video studio</div>
          </div>
        </div>

        <nav className="sidebar-scroll">
          {NAV_GROUPS.map((group, i) => (
            <div key={group.label || i}>
              {group.label && <div className="nav-group-label">{group.label}</div>}
              {group.items.filter((item) => (item.key !== "lipsync" || lipsyncOn) && (item.key !== "ai-video" || capabilities?.ai_video_configured) && !(capabilities?.disabled_features || []).includes(NAV_FEATURE[item.key])).map(renderNavItem)}
            </div>
          ))}
          {showAccount && (
            <div>
              <div className="nav-group-label">Account</div>
              {accountItems.map(renderNavItem)}
            </div>
          )}
        </nav>

        {/* Operator-only: shows which provider integrations are configured -- meaningless (and
            a little alarming if some are off) to a paying customer. LOCAL_USER, used when
            sign-in isn't configured, is an admin, so this stays visible in local dev. */}
        {user?.is_admin && (
          <div className="sidebar-footer">
            <CapabilitiesBar capabilities={capabilities} />
          </div>
        )}
      </aside>
      <div className={`sidebar-scrim${navOpen ? " open" : ""}`} onClick={() => setNavOpen(false)} />

      <div className="main-col">
        <header className="topbar">
          <button className="menu-btn" onClick={() => setNavOpen(true)} aria-label="Open navigation">
            <Icon name="menu" size={20} />
          </button>
          <div className="page-heading">
            <h1 className="page-title">{pageTitle}</h1>
            <p className="page-sub">{pageSub}</p>
          </div>
          <div className="topbar-right">
            {tab !== "create" && (
              <button className="btn btn-primary hide-mobile" onClick={() => setTab("create")}>
                <Icon name="plus" size={16} stroke={2.4} /> New video
              </button>
            )}
            {showAccount && (
              <>
                <CreditsBadge balance={user.credit_balance} freeLeft={user.free_daily_left} freePerDay={user.free_daily_per_day} onClick={() => setTab("credits")} />
                <UserMenu
                  user={user}
                  onLoggedOut={() => setUser(null)}
                  onOpenReferral={() => setTab("referral")}
                  onOpenAccount={() => setTab("account")}
                />
              </>
            )}
          </div>
        </header>

      <main className="app-main">
        <div key={tab} className="tab-panel">
          {tab === "credits" && <BuyCreditsPage user={user} purchaseStatus={purchaseStatus} onRefreshUser={() => api.me().then(setUser).catch(() => {})} />}
          {tab === "referral" && <ReferralPage />}
          {tab === "connect" && <ConnectPage />}
          {tab === "account" && <AccountPage user={user} onDeleted={() => { setUser(null); window.location.assign("/"); }} />}
          {tab === "dashboard" && <DashboardPage onNavigate={setTab} disabled={capabilities?.disabled_features || []} />}
          {tab === "create" && <CreatePage />}
          {tab === "slideshow" && <SlideshowPage />}
          {tab === "batch" && <BatchPage />}
          {tab === "repurpose" && <RepurposePage />}
          {tab === "translate" && <TranslatePage />}
          {tab === "audio" && <AudioPage />}
          {tab === "image" && (
            <ImagePage
              onAnimate={(img) => {
                setAnimateImage(img);
                setTab("ai-video");
              }}
            />
          )}
          {tab === "ai-video" && <AiVideoPage startImage={animateImage} onClearStartImage={() => setAnimateImage(null)} />}
          {tab === "avatar" && <AvatarPage />}
          {tab === "lipsync" && <LipSyncPage />}
          {tab === "voice-library" && <VoiceLibraryPage />}
          {tab === "clone-voice" && <CloneVoicePage />}
          {tab === "audio-tools" && <AudioToolsPage />}
          {tab === "brand-kits" && <BrandKitsPage />}
          {tab === "library" && <LibraryPage />}
          {tab === "help" && <HelpPage supportEmail={authConfig?.support_email} />}
        </div>
      </main>

      <footer className="app-footer">
        <div>© {new Date().getFullYear()} Quorvid</div>
        <div style={{ marginTop: 6 }}>
          <a href={LEGAL_LINKS.terms} target="_blank" rel="noopener noreferrer" style={footerLinkStyle}>Terms of Service</a>
          {" · "}
          <a href={LEGAL_LINKS.privacy} target="_blank" rel="noopener noreferrer" style={footerLinkStyle}>Privacy Policy</a>
          {" · "}
          <a href={LEGAL_LINKS.refund} target="_blank" rel="noopener noreferrer" style={footerLinkStyle}>Refund Policy</a>
        </div>
      </footer>
      </div>
    </div>
  );
}

const footerLinkStyle = { color: "var(--text-faint)", textDecoration: "underline" };
