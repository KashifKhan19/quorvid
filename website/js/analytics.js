/* Quorvid cookie choice + Google Analytics.
   Google Analytics is NOT loaded, and nothing is sent to Google, until the visitor clicks Accept.
   The choice is remembered in this browser only (localStorage). */
(function () {
  var GA_ID = ""; // put YOUR Google Analytics ID here (e.g. "G-XXXXXXXXXX"); empty = analytics fully off
  var KEY = "qv_cookie_choice";

  function get() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function set(v) { try { localStorage.setItem(KEY, v); } catch (e) { /* private mode: asked again next visit */ } }

  function loadGA() {
    if (!GA_ID || window.__qvGA) return;
    window.__qvGA = true;
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag("js", new Date());
    window.gtag("config", GA_ID);
    var s = document.createElement("script");
    s.async = true;
    s.src = "https://www.googletagmanager.com/gtag/js?id=" + GA_ID;
    document.head.appendChild(s);
  }

  function clearGoogleCookies() {
    var host = location.hostname.split(".");
    var domains = [location.hostname, "." + host.slice(-2).join(".")];
    document.cookie.split(";").forEach(function (c) {
      var name = c.split("=")[0].trim();
      if (name.indexOf("_ga") === 0 || name.indexOf("_gid") === 0) {
        domains.forEach(function (d) {
          document.cookie = name + "=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/; domain=" + d;
        });
        document.cookie = name + "=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
      }
    });
  }

  function showBanner() {
    if (document.getElementById("qv-cookie-banner")) return;
    var box = document.createElement("div");
    box.id = "qv-cookie-banner";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-label", "Cookie choice");
    box.style.cssText =
      "position:fixed;left:16px;right:16px;bottom:16px;z-index:99999;max-width:560px;margin:0 auto;padding:14px 16px;" +
      "background:#161a26;color:#e8eaf2;border:1px solid #333a52;border-radius:12px;box-shadow:0 12px 32px rgba(0,0,0,.4);" +
      "font:14px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;";
    box.innerHTML =
      '<div style="margin-bottom:10px">May we use Google Analytics cookies to see which pages are visited and where visitors come from? ' +
      'Nothing is sent to Google unless you accept. <a href="/privacy/" style="color:#a99bff">Privacy Policy</a></div>' +
      '<div style="display:flex;gap:8px;justify-content:flex-end">' +
      '<button id="qv-decline" type="button" style="padding:8px 14px;border-radius:8px;border:1px solid #4a5170;background:transparent;color:#e8eaf2;font:inherit;cursor:pointer">Decline</button>' +
      '<button id="qv-accept" type="button" style="padding:8px 14px;border-radius:8px;border:0;background:linear-gradient(135deg,#7c5cff,#ff5c9e);color:#fff;font:inherit;font-weight:600;cursor:pointer">Accept</button>' +
      "</div>";
    document.body.appendChild(box);
    document.getElementById("qv-accept").onclick = function () { set("granted"); box.remove(); loadGA(); };
    document.getElementById("qv-decline").onclick = function () {
      var was = get() === "granted" || window.__qvGA;
      set("denied");
      box.remove();
      if (was) { clearGoogleCookies(); location.reload(); }
    };
  }

  window.qvCookieSettings = function () {
    showBanner();
  };

  function start() {
    var choice = get();
    if (choice === "granted") loadGA();
    else if (choice !== "denied") showBanner();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
