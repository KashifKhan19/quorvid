# Quorvid marketing site

A standalone, static marketing/landing site for Quorvid — separate from `frontend/` (which is the
actual product app). No build step, no dependencies: plain HTML/CSS/JS, deployable anywhere that
serves static files (Vercel, Netlify, GitHub Pages, S3, etc.).

## Before you deploy

Already done for the launch on `quorvid.com`: the app URL (`js/config.js` -> `https://app.quorvid.com`), the
1200x630 `assets/og-image.png`, and the canonical domain in `index.html`, `robots.txt` and `sitemap.xml`.

If the domain or app URL ever changes, update those three places again.

## Launch switch ("Coming soon")

While the app isn't deployed, every Sign in / Get started button shows a "Coming soon" box. When the app is live at
`https://app.quorvid.com`, set `window.QUORVID_APP_LIVE = true;` in [js/config.js](js/config.js) and redeploy the site.

## Preview locally

No server required — just open `index.html` directly in a browser, or serve the folder with
anything static:

```bash
npx serve website
```

## Structure

```
website/
├── index.html        All page content, meta tags, JSON-LD structured data
├── css/style.css      Design tokens match the product app's dark theme exactly
├── js/config.js        <- the one line you edit before deploying
├── js/main.js          Mobile nav, scroll-reveal animation, FAQ accordion
├── assets/favicon.svg  Same Quorvid mark used in the product app
├── robots.txt
└── sitemap.xml
```

## Design notes

- The "product preview" panel in the hero and the Showcase section are illustrative mockups built
  with CSS, not real screenshots — swap them for actual product screenshots once the app is
  deployed and there's real generated content to show off.
- Colors, radii, and type scale are pulled directly from `frontend/src/index.css` so the marketing
  site and the app feel like the same product.

## Pages and the SEO builder

Home, Terms, Privacy and Refund are hand-written. The nine use-case pages and three guides are generated from
`website-tools/content.py` by `website-tools/build.py` (not deployed). Re-run it after any copy change:

    backend\venv\Scripts\python.exe website-tools\build.py

Page addresses are folders (`/terms/`, `/text-to-video/`) so they work the same locally and on Cloudflare Pages.
