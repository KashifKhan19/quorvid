// Google Analytics for the app. NOTHING is loaded or sent to Google until the visitor clicks Accept in the
// cookie banner (components/ConsentBanner.jsx). The choice is remembered in this browser only.
// Never put personal data (emails, names, ids, video text) into events.

const GA_ID = ""; // put YOUR Google Analytics ID here (e.g. "G-XXXXXXXXXX"); empty = analytics fully off
const KEY = "qv_cookie_choice";

export function getChoice() {
  try { return localStorage.getItem(KEY); } catch { return null; }
}

export function saveChoice(value) {
  try { localStorage.setItem(KEY, value); } catch { /* private mode: we simply ask again next visit */ }
}

export function loadAnalytics() {
  if (!GA_ID || window.__qvGA) return;
  window.__qvGA = true;
  window.dataLayer = window.dataLayer || [];
  window.gtag = function gtag() { window.dataLayer.push(arguments); };
  window.gtag("js", new Date());
  window.gtag("config", GA_ID, { send_page_view: true });
  const s = document.createElement("script");
  s.async = true;
  s.src = `https://www.googletagmanager.com/gtag/js?id=${GA_ID}`;
  document.head.appendChild(s);
}

export function clearGoogleCookies() {
  const parts = location.hostname.split(".");
  const domains = [location.hostname, "." + parts.slice(-2).join(".")];
  document.cookie.split(";").forEach((c) => {
    const name = c.split("=")[0].trim();
    if (name.startsWith("_ga") || name.startsWith("_gid")) {
      domains.forEach((d) => { document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/; domain=${d}`; });
      document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/`;
    }
  });
}

// Which screen of the app was opened (the app has no separate addresses per screen). Only a short name, nothing personal.
export function trackScreen(name) {
  if (!window.__qvGA || !window.gtag) return;
  window.gtag("event", "screen_view", { screen_name: String(name).slice(0, 40) });
}

// Start automatically if the visitor accepted earlier.
if (getChoice() === "granted") loadAnalytics();
