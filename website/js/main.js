(function () {
  "use strict";

  var APP_URL = window.QUORVID_APP_URL || "#";

  // Point every login / CTA link at the deployed app -- or, until the app is live (see config.js),
  // show a "Coming soon" box instead of sending people to a page that doesn't exist yet.
  var appLive = window.QUORVID_APP_LIVE === true;
  var appLinks = document.querySelectorAll("[data-app-link]");

  function showComingSoon(opener) {
    var overlay = document.createElement("div");
    overlay.className = "soon-overlay";
    overlay.innerHTML =
      '<div class="soon-box" role="dialog" aria-modal="true" aria-labelledby="soon-title">' +
      '<div class="soon-badge">Taking a short break</div>' +
      '<h2 id="soon-title">Quorvid is paused for now</h2>' +
      "<p>The app is offline while we set up payments, so signing in isn't available right now. " +
      'Want to hear when it is back? Email <a href="mailto:support@quorvid.com?subject=Notify%20me%20when%20Quorvid%20is%20back">support@quorvid.com</a> and we will let you know.</p>' +
      '<button type="button" class="btn btn-primary soon-close">Got it</button>' +
      "</div>";
    document.body.appendChild(overlay);
    var closeBtn = overlay.querySelector(".soon-close");
    var mail = overlay.querySelector("a");

    function close() {
      document.removeEventListener("keydown", onKey);
      overlay.remove();
      if (opener && opener.focus) opener.focus();
    }
    function onKey(e) {
      if (e.key === "Escape") return close();
      if (e.key === "Tab") { // keep keyboard focus inside the box
        var first = mail, last = closeBtn;
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    }
    closeBtn.addEventListener("click", close);
    overlay.addEventListener("click", function (e) { if (e.target === overlay) close(); });
    document.addEventListener("keydown", onKey);
    closeBtn.focus();
  }

  appLinks.forEach(function (el) {
    if (appLive) {
      el.setAttribute("href", APP_URL);
    } else {
      el.setAttribute("href", "#");
      el.addEventListener("click", function (e) {
        e.preventDefault();
        showComingSoon(el);
      });
    }
  });

  // Mobile nav toggle.
  var navToggle = document.querySelector(".nav-toggle");
  var nav = document.querySelector(".nav-links");
  if (navToggle && nav) {
    navToggle.addEventListener("click", function () {
      var open = nav.classList.toggle("open");
      navToggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
    nav.querySelectorAll("a").forEach(function (link) {
      link.addEventListener("click", function () {
        nav.classList.remove("open");
        navToggle.setAttribute("aria-expanded", "false");
      });
    });
  }

  // Header shadow/elevation once the page scrolls.
  var header = document.querySelector(".site-header");
  if (header) {
    var onScroll = function () {
      header.classList.toggle("scrolled", window.scrollY > 8);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  // Scroll-reveal animation, respects prefers-reduced-motion.
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var revealTargets = document.querySelectorAll("[data-reveal]");
  if (reduceMotion || !("IntersectionObserver" in window)) {
    revealTargets.forEach(function (el) { el.classList.add("is-visible"); });
  } else {
    var observer = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12, rootMargin: "0px 0px -40px 0px" }
    );
    revealTargets.forEach(function (el) { observer.observe(el); });
  }

  // FAQ accordion.
  document.querySelectorAll(".faq-item").forEach(function (item) {
    var question = item.querySelector(".faq-question");
    question.addEventListener("click", function () {
      var isOpen = item.classList.contains("open");
      document.querySelectorAll(".faq-item.open").forEach(function (openItem) {
        if (openItem !== item) {
          openItem.classList.remove("open");
          openItem.querySelector(".faq-question").setAttribute("aria-expanded", "false");
        }
      });
      item.classList.toggle("open", !isOpen);
      question.setAttribute("aria-expanded", (!isOpen).toString());
    });
  });

  // Current year in the footer.
  var yearEl = document.getElementById("year");
  if (yearEl) yearEl.textContent = new Date().getFullYear();
})();
