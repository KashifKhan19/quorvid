"""Builds the Quorvid marketing site's SEO structure. Safe to run repeatedly (idempotent).

    python website-tools/build.py

What it does:
  1. moves terms/privacy/refund from `x.html` to clean `x/index.html` addresses (once);
  2. refreshes header + footer + internal links on the home page and legal pages;
  3. adds structured data (Organization, WebSite, FAQPage) and an "explore" section to the home page;
  4. generates the use-case pages and guides from content.py;
  5. writes sitemap.xml and the apple-touch-icon.
Only the `website/` folder is deployed; this folder (website-tools/) is not.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import content  # noqa: E402
import shell  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent / "website"
LEGAL = ["terms", "privacy", "refund"]
MARK_HOME_LD = "<!-- seo:home-ld -->"
MARK_EXPLORE = "<!-- seo:explore -->"
MARK_CSS = "/* seo-pages */"


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def write(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------------------------------- 1) legal pages -> folders
def fix_links(text: str) -> str:
    text = text.replace('href="index.html#', 'href="/#').replace('href="index.html"', 'href="/"')
    for name in LEGAL:
        text = text.replace(f'href="{name}.html"', f'href="/{name}/"')
        text = text.replace(f"https://quorvid.com/{name}.html", f"https://quorvid.com/{name}/")
    text = text.replace('href="css/', 'href="/css/').replace('href="assets/', 'href="/assets/').replace('src="js/', 'src="/js/')
    return text


def refresh_chrome(text: str) -> str:
    """Same header, footer and favicon links on every hand-written page."""
    text = re.sub(r'<header class="site-header">.*?</header>', lambda m: shell.header_html(), text, count=1, flags=re.S)
    text = re.sub(r'<footer class="site-footer">.*?</footer>', lambda m: shell.footer_html(), text, count=1, flags=re.S)
    if "apple-touch-icon" not in text:
        text = re.sub(r'(<link rel="icon"[^>]*/>)', r'\1\n<link rel="apple-touch-icon" href="/assets/apple-touch-icon.png" />', text, count=1)
    return text


def migrate_legal() -> None:
    for name in LEGAL:
        old, new = ROOT / f"{name}.html", ROOT / name / "index.html"
        src = read(old) if old.exists() else (read(new) if new.exists() else None)
        if src is None:
            raise SystemExit(f"missing {name} page")
        write(new, refresh_chrome(fix_links(src)))
        if old.exists():
            old.unlink()
    print("legal pages ->", ", ".join(f"/{n}/" for n in LEGAL))


# ---------------------------------------------------------------------------------------- 3) home page
def home_faq(text: str) -> list[tuple[str, str]]:
    pairs = re.findall(
        r'<button class="faq-question"[^>]*>\s*(.*?)\s*<svg.*?</button>\s*<div class="faq-answer"><p>(.*?)</p></div>', text, flags=re.S
    )
    return [(q.strip(), a.strip()) for q, a in pairs]


def patch_home() -> None:
    p = ROOT / "index.html"
    text = fix_links(read(p))
    text = refresh_chrome(text)
    text = re.sub(r'<meta name="keywords"[^>]*/>\n', "", text)
    if 'name="robots"' not in text:
        text = text.replace('<meta name="theme-color"', '<meta name="robots" content="index, follow, max-image-preview:large" />\n<meta name="theme-color"', 1)
    # claims must match the product: the voices cover 75 languages (322 voices), not "100+"
    text = text.replace("Re-voice a video into 100+ languages", "Re-voice a video into 75 languages")
    text = text.replace("<strong>Many languages</strong>", "<strong>75 languages</strong>")
    text = text.replace("Many languages, including right-to-left scripts", "75 languages, including right-to-left scripts")
    if MARK_HOME_LD not in text:
        faq = home_faq(text)
        blocks = [
            {"@context": "https://schema.org", "@type": "Organization", "name": "Quorvid", "url": shell.SITE,
             "logo": f"{shell.SITE}/assets/apple-touch-icon.png", "email": "support@quorvid.com"},
            {"@context": "https://schema.org", "@type": "WebSite", "name": "Quorvid", "url": shell.SITE},
        ]
        if faq:
            blocks.append(shell.faq_ld(faq))
        text = text.replace("</head>", MARK_HOME_LD + "\n" + shell.jsonld(*blocks) + "</head>", 1)
    cards = shell.related_html([s for s, _, _ in shell.USE_CASES])
    section = (
        "  " + MARK_EXPLORE + chr(10) + '  <section class="section" id="use-cases">' + chr(10) + '    <div class="container">' + chr(10)
        + '      <div class="section-head">' + chr(10) + '        <span class="eyebrow">Explore</span>' + chr(10)
        + '        <h2>What you can make with Quorvid</h2>' + chr(10) + '        <p>Pick a goal and see how Quorvid handles it.</p>' + chr(10)
        + '      </div>' + chr(10) + '      ' + cards + chr(10) + '    </div>' + chr(10) + '  </section>' + chr(10) + chr(10)
    )
    if MARK_EXPLORE in text:  # refresh on every run so new pages appear
        text = re.sub(re.escape("  " + MARK_EXPLORE) + r".*?(?=  <!-- FAQ -->)", lambda m: section, text, count=1, flags=re.S)
    else:
        text = text.replace("  <!-- FAQ -->", section + "  <!-- FAQ -->", 1)
    write(p, text)
    print("home page patched")


# ---------------------------------------------------------------------------------------- 4) generated pages
def build_pages() -> list[str]:
    slugs = []
    labels = {slug: label for slug, label, _ in shell.USE_CASES}
    for page in content.PAGES:
        trail = [content.HOME, (labels[page["slug"]], page["slug"])]
        write(ROOT / page["slug"] / "index.html", shell.page_html(trail=trail, **page))
        slugs.append(page["slug"])
    for page in content.GUIDE_PAGES:
        trail = [content.HOME, ("Guides", "guides"), (page["h1"], page["slug"])]
        write(ROOT / page["slug"] / "index.html", shell.page_html(trail=trail, **page))
        slugs.append(page["slug"])
    # hub
    hub = content.GUIDES_HUB
    cards = "\n".join(
        f'      <a class="related-card" href="/{s}/"><strong>{shell.esc(t)}</strong><span>Read the guide</span></a>' for s, t in shell.GUIDES
    )
    body = f'      <h2>Guides</h2>\n      <div class="related-grid">\n{cards}\n      </div>\n'
    write(ROOT / "guides" / "index.html", shell.page_html(
        slug="guides", title=hub["title"], description=hub["description"], h1=hub["h1"], lead=hub["lead"],
        trail=[content.HOME, ("Guides", "guides")], body=body, related=[s for s, _, _ in shell.USE_CASES[:3]], eyebrow="Guides",
    ))
    slugs.append("guides")
    print(f"generated {len(slugs)} pages")
    return slugs


# ---------------------------------------------------------------------------------------- 5) sitemap, icon, css
def write_sitemap(slugs: list[str]) -> None:
    def entry(slug: str, freq: str, prio: str) -> str:
        return (f"  <url>\n    <loc>{shell.url(slug)}</loc>\n    <lastmod>{shell.UPDATED}</lastmod>\n"
                f"    <changefreq>{freq}</changefreq>\n    <priority>{prio}</priority>\n  </url>")

    rows = [entry("", "weekly", "1.0")]
    rows += [entry(s, "monthly", "0.8") for s in slugs if not s.startswith("guides")]
    rows += [entry(s, "monthly", "0.6") for s in slugs if s.startswith("guides")]
    rows += [entry(n, "yearly", "0.3") for n in LEGAL]
    write(ROOT / "sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + "\n".join(rows) + "\n</urlset>\n")
    print(f"sitemap: {len(rows)} urls")


def write_icon() -> None:
    from PIL import Image, ImageDraw

    out = ROOT / "assets" / "apple-touch-icon.png"
    size = 180
    tile = Image.new("RGB", (size, size))
    px = tile.load()
    for y in range(size):
        for x in range(size):
            t = (x + y) / (2 * size - 2)
            px[x, y] = (int(124 + 131 * t), 92, int(255 - 97 * t))
    d = ImageDraw.Draw(tile)
    s = size / 24

    def pt(x, y):
        return (x * s, y * s)

    for pts in (((3, 7.5), (3, 3), (7.5, 3)), ((16.5, 3), (21, 3), (21, 7.5)), ((3, 16.5), (3, 21), (7.5, 21)), ((16.5, 21), (21, 21), (21, 16.5))):
        d.line([pt(*p) for p in pts], fill="white", width=9, joint="curve")
    d.polygon([pt(9.5, 8.3), pt(9.5, 15.7), pt(16.7, 12)], fill="white")
    tile.save(out, "PNG", optimize=True)
    print("icon:", out.name)


CSS = MARK_CSS + """
.page .crumbs { font-size: 13px; color: var(--text-faint); margin-bottom: 18px; }
.page .crumbs a { color: var(--text-dim); text-decoration: none; }
.page .crumbs a:hover { color: var(--text); }
.page .crumbs span[aria-hidden] { margin: 0 4px; }
.page .legal-lead { font-size: 18px; color: var(--text-dim); margin: 14px 0 0; }
.page-actions { display: flex; gap: 12px; flex-wrap: wrap; margin: 22px 0 8px; }
.legal a.btn { text-decoration: none; }
.legal a.btn-primary { color: #fff; }
.legal a.btn-secondary { color: var(--text); }
.page ol { margin: 0 0 14px; padding-left: 22px; list-style: decimal; }
.page code { background: var(--bg-elevated); border: 1px solid var(--border-soft); padding: 1px 6px; border-radius: 6px; font-size: 0.92em; color: var(--text); }
.page-faq { margin: 12px 0 0; max-width: none; }
.page .faq-answer p { color: var(--text-dim); }
.faq-item.open .faq-answer { max-height: 420px; }
.related-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 14px; margin-top: 14px; }
.related-card, .legal a.related-card {
  display: flex; flex-direction: column; gap: 6px; padding: 18px; border-radius: var(--radius-sm); text-decoration: none;
  background: var(--bg-card); border: 1px solid var(--border-soft); color: var(--text);
  transition: border-color 0.15s var(--ease), transform 0.15s var(--ease);
}
.related-card:hover { border-color: var(--border-strong); transform: translateY(-2px); }
.related-card strong { font-size: 15.5px; }
.related-card span { font-size: 13.5px; line-height: 1.5; color: var(--text-dim); }
#use-cases .related-grid { grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); }

/* demo video player (How it works) */
.demo-card{margin:22px 0 30px;padding:14px;border:1px solid var(--border,#262c3d);border-radius:16px;background:rgba(255,255,255,.03);max-width:100%}
.demo-card video{display:block;width:100%;max-width:100%;height:auto;border-radius:10px;background:#000;aspect-ratio:16/9}
.demo-controls{display:flex;flex-wrap:wrap;gap:14px;align-items:center;justify-content:space-between;margin-top:12px;font-size:.95rem}
.demo-voice{display:flex;gap:8px;align-items:center}
.demo-voice button{padding:7px 14px;border-radius:999px;border:1px solid var(--border,#333a52);background:transparent;color:inherit;font:inherit;cursor:pointer}
.demo-voice button[aria-pressed="true"]{background:linear-gradient(135deg,#7c5cff,#ff5c9e);border-color:transparent;color:#fff}
.demo-subs{display:flex;gap:8px;align-items:center}
.demo-subs select{padding:7px 10px;border-radius:8px;border:1px solid var(--border,#333a52);background:#0b0d14;color:inherit;font:inherit}
"""


def patch_css() -> None:
    p = ROOT / "css" / "style.css"
    text = read(p)
    if MARK_CSS in text:
        text = text[: text.index(MARK_CSS)].rstrip() + "\n\n"
    else:
        text = text.rstrip() + "\n\n"
    write(p, text + CSS)



NOT_FOUND_BODY = """<body>
<div class="bg-glow" aria-hidden="true"></div>

__HEADER__

<main class="legal page">
  <div class="container legal-wrap">
    <article>
      <h1>Page not found</h1>
      <p class="legal-lead">That page doesn't exist, or it has moved.</p>
      <div class="page-actions"><a href="/" class="btn btn-primary">Go to the home page</a><a href="/guides/" class="btn btn-secondary">Read the guides</a></div>
    </article>
  </div>
</main>

__FOOTER__

<script src="/js/config.js"></script>
<script src="/js/main.js"></script>
</body>
</html>
"""

def copy_connector() -> None:
    """The MCP connector users download lives in mcp-server/; the website serves a copy of the latest version."""
    src = ROOT.parent / "mcp-server" / "quorvid_mcp.py"
    write(ROOT / "downloads" / "quorvid_mcp.py", src.read_text(encoding="utf-8"))
    print("connector copied to /downloads/quorvid_mcp.py")


def write_hosting_files() -> None:
    """Cloudflare Pages reads _headers and _redirects from the site root; 404.html is its not-found page."""
    write(ROOT / "_headers", """/*
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()

/assets/*
  Cache-Control: public, max-age=86400

/css/*
  Cache-Control: public, max-age=3600

/js/*
  Cache-Control: public, max-age=3600

/downloads/*
  Content-Type: text/plain; charset=utf-8
  Cache-Control: public, max-age=300
""")
    write(ROOT / "_redirects", """# the legal pages used to live at x.html
/terms.html /terms/ 301
/privacy.html /privacy/ 301
/refund.html /refund/ 301
""")
    head = shell.head_html(title="Page not found | Quorvid", description="That page does not exist. Head back to Quorvid.", slug="404")
    head = head.replace('content="index, follow, max-image-preview:large"', 'content="noindex, follow"')
    head = re.sub(r'<link rel="canonical"[^>]*/>' + chr(10), "", head)
    body = NOT_FOUND_BODY.replace("__HEADER__", shell.header_html()).replace("__FOOTER__", shell.footer_html())
    page = head + body
    write(ROOT / "404.html", page)
    print("hosting files: _headers, _redirects, 404.html")


def inject_analytics() -> None:
    """Cookie choice + Google Analytics (loads only after Accept). Copies js/analytics.js and adds it to every page."""
    src = Path(__file__).parent / "analytics.js"
    write(ROOT / "js" / "analytics.js", read(src))
    tag = '<script defer src="/js/analytics.js"></script>'
    count = 0
    for f in ROOT.rglob("*.html"):
        if "downloads" in f.parts:
            continue
        t = read(f)
        if tag in t or "</head>" not in t:
            continue
        write(f, t.replace("</head>", "  " + tag + chr(10) + "</head>", 1))
        count += 1
    print(f"analytics script added to {count} page(s)")


def audit(slugs: list[str]) -> None:
    print("\n--- page audit (title chars / description chars / words)")
    seen_titles, seen_desc = {}, {}
    for slug in slugs + LEGAL + [""]:
        f = ROOT / slug / "index.html" if slug else ROOT / "index.html"
        t = read(f)
        title = re.search(r"<title>(.*?)</title>", t, re.S).group(1)
        desc = re.search(r'<meta name="description" content="(.*?)"', t, re.S).group(1)
        words = len(re.sub(r"<[^>]+>", " ", re.search(r"<main.*?</main>", t, re.S).group(0)).split())
        h1s = len(re.findall(r"<h1", t))
        flag = []
        if len(title) > 65: flag.append("long title")
        if len(desc) > 160: flag.append("long desc")
        if h1s != 1: flag.append(f"{h1s} h1")
        if title in seen_titles: flag.append("DUPLICATE title")
        if desc in seen_desc: flag.append("DUPLICATE desc")
        seen_titles[title] = seen_desc[desc] = slug
        print(f"/{slug:<48} {len(title):>3} {len(desc):>4} {words:>5}  {' '.join(flag)}")


if __name__ == "__main__":
    migrate_legal()
    patch_home()
    pages = build_pages()
    write_icon()
    patch_css()
    copy_connector()
    write_hosting_files()
    write_sitemap(pages)
    inject_analytics()
    audit(pages)
