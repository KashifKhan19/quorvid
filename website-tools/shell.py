"""Shared HTML shell (head, header, footer, JSON-LD) for the Quorvid marketing site.

Used by build.py for every generated page and to refresh the header/footer of the hand-written ones
(home, terms, privacy, refund) so navigation and internal links stay identical everywhere.
All asset links are root-absolute (/css/style.css) so a page works at any depth.
"""

from __future__ import annotations

import html
import json

SITE = "https://quorvid.com"
UPDATED = "2026-10-25"  # lastmod / dateModified for every page built in this pass

BRAND_SVG = (
    '<span class="brand-mark" aria-hidden="true"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
    'xmlns="http://www.w3.org/2000/svg"><path d="M3,7.5 L3,3 L7.5,3" stroke="#fff" stroke-width="1.8" stroke-linecap="round" '
    'stroke-linejoin="round"/><path d="M16.5,3 L21,3 L21,7.5" stroke="#fff" stroke-width="1.8" stroke-linecap="round" '
    'stroke-linejoin="round"/><path d="M3,16.5 L3,21 L7.5,21" stroke="#fff" stroke-width="1.8" stroke-linecap="round" '
    'stroke-linejoin="round"/><path d="M16.5,21 L21,21 L21,16.5" stroke="#fff" stroke-width="1.8" stroke-linecap="round" '
    'stroke-linejoin="round"/><polygon points="9.5,8.3 9.5,15.7 16.7,12" fill="#fff"/></svg></span>'
)

# (slug, short label for footer / related cards, one-line blurb for related cards)
USE_CASES = [
    ("text-to-video", "Text to video", "Type a topic or paste a script and get a finished, narrated, captioned video."),
    ("faceless-video-generator", "Faceless videos", "Make channel-ready videos with no camera, no face and no editing timeline."),
    ("youtube-shorts-generator", "YouTube Shorts maker", "Vertical 9:16 videos with word-by-word captions, ready for Shorts, Reels and TikTok."),
    ("urdu-video-generator", "Urdu video generator", "Urdu narration and correctly shaped right-to-left captions, built in."),
    ("ai-video-dubbing", "Video translator & dubbing", "Re-voice a video in another language and keep the visuals in step."),
    ("long-video-to-shorts", "Long video to Shorts", "Cut a long video into short vertical clips built around the best moments."),
    ("ai-voiceover-generator", "AI voiceover generator", "Turn any script into narration with free standard voices or premium voices."),
    ("ai-thumbnail-maker", "AI thumbnail maker", "Make a YouTube thumbnail from your video's best frame or an AI background."),
    ("bulk-video-generator", "Bulk video generator", "Queue up to 50 videos from a list of topics or scripts and download them as one ZIP."),
    ("how-it-works", "How Quorvid works", "Watch a one-minute demo: type a topic, pick a voice, get a finished video."),
    ("connect-claude", "Use Quorvid with Claude", "Ask Claude or another AI assistant to make videos with your account, with a spending limit you control."),
]
GUIDES = [
    ("guides/how-to-start-a-faceless-youtube-channel", "How to start a faceless YouTube channel"),
    ("guides/how-to-write-a-youtube-shorts-script", "How to write a YouTube Shorts script"),
    ("guides/how-to-add-captions-to-videos", "How to add captions to a video"),
]


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def url(slug: str) -> str:
    """Public URL for a slug ('' = home)."""
    return f"{SITE}/{slug}/" if slug else f"{SITE}/"


def jsonld(*blocks: dict) -> str:
    return "".join(
        '<script type="application/ld+json">\n' + json.dumps(b, ensure_ascii=False, indent=2) + "\n</script>\n" for b in blocks
    )


def nav_html() -> str:
    return (
        '<nav class="nav-links" aria-label="Primary">\n'
        '      <a href="/#features">Features</a>\n'
        '      <a href="/#how-it-works">How it works</a>\n'
        '      <a href="/#pricing">Pricing</a>\n'
        '      <a href="/guides/">Guides</a>\n'
        '      <a href="/#faq">FAQ</a>\n'
        "    </nav>"
    )


def header_html() -> str:
    return (
        '<header class="site-header">\n  <div class="container">\n'
        f'    <a href="/" class="brand">{BRAND_SVG}Quorvid</a>\n'
        f"    {nav_html()}\n"
        '    <div class="header-actions">\n'
        '      <a href="#" data-app-link class="btn btn-ghost">Sign in</a>\n'
        '      <a href="#" data-app-link class="btn btn-primary">Get started</a>\n'
        '      <button class="nav-toggle" aria-label="Toggle menu" aria-expanded="false"><span></span></button>\n'
        "    </div>\n  </div>\n</header>"
    )


def footer_html() -> str:
    uses = "\n".join(f'            <li><a href="/{slug}/">{esc(label)}</a></li>' for slug, label, _ in USE_CASES)
    return (
        '<footer class="site-footer">\n  <div class="container">\n    <div class="footer-top">\n'
        '      <div class="footer-brand">\n'
        f'        <a href="/" class="brand">{BRAND_SVG}Quorvid</a>\n'
        "        <p>Turn any idea into a finished, narrated video — script, voice, visuals, and captions, generated automatically.</p>\n"
        "      </div>\n      <div class=\"footer-cols\">\n"
        '        <div class="footer-col">\n          <h4>Product</h4>\n          <ul>\n'
        '            <li><a href="/#features">Features</a></li>\n'
        '            <li><a href="/#how-it-works">How it works</a></li>\n'
        '            <li><a href="/#pricing">Pricing</a></li>\n'
        '            <li><a href="/guides/">Guides</a></li>\n'
        '            <li><a href="/#faq">FAQ</a></li>\n'
        "          </ul>\n        </div>\n"
        f'        <div class="footer-col">\n          <h4>Use cases</h4>\n          <ul>\n{uses}\n          </ul>\n        </div>\n'
        '        <div class="footer-col">\n          <h4>Account</h4>\n          <ul>\n'
        '            <li><a href="#" data-app-link>Sign in</a></li>\n'
        '            <li><a href="#" data-app-link>Get started</a></li>\n'
        "          </ul>\n        </div>\n"
        '        <div class="footer-col">\n          <h4>Legal</h4>\n          <ul>\n'
        '            <li><a href="/terms/">Terms of Service</a></li>\n'
        '            <li><a href="/privacy/">Privacy Policy</a></li>\n'
        '            <li><a href="/refund/">Refund Policy</a></li>\n'
        '            <li><a href="mailto:support@quorvid.com">Contact support</a></li>\n'
        "          </ul>\n        </div>\n      </div>\n    </div>\n"
        '    <div class="footer-bottom">\n      <span>© <span id="year"></span> Quorvid</span>\n'
        "      <span>Based in Pakistan</span>\n    </div>\n  </div>\n</footer>"
    )


def head_html(*, title: str, description: str, slug: str, og_type: str = "website", extra_jsonld: str = "") -> str:
    canonical = url(slug)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}" />
<meta name="robots" content="index, follow, max-image-preview:large" />
<meta name="theme-color" content="#0b0d14" />
<link rel="canonical" href="{canonical}" />
<link rel="icon" type="image/svg+xml" href="/assets/favicon.svg" />
<link rel="apple-touch-icon" href="/assets/apple-touch-icon.png" />
<meta property="og:type" content="{og_type}" />
<meta property="og:site_name" content="Quorvid" />
<meta property="og:title" content="{esc(title)}" />
<meta property="og:description" content="{esc(description)}" />
<meta property="og:url" content="{canonical}" />
<meta property="og:image" content="{SITE}/assets/og-image.png" />
<meta name="twitter:card" content="summary_large_image" />
<meta name="twitter:title" content="{esc(title)}" />
<meta name="twitter:description" content="{esc(description)}" />
<meta name="twitter:image" content="{SITE}/assets/og-image.png" />
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
<link rel="stylesheet" href="/css/style.css" />
{extra_jsonld}</head>
"""


def breadcrumb_ld(trail: list[tuple[str, str]]) -> dict:
    """trail = [(name, slug), ...] starting with Home."""
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": url(slug)} for i, (name, slug) in enumerate(trail)
        ],
    }


def faq_ld(faq: list[tuple[str, str]]) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": html.unescape(_strip_tags(a))}}
            for q, a in faq
        ],
    }


def _strip_tags(text: str) -> str:
    import re

    return re.sub(r"<[^>]+>", "", text)


def faq_html(faq: list[tuple[str, str]]) -> str:
    chevron = (
        '<svg class="chevron" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>'
    )
    items = []
    for i, (q, a) in enumerate(faq):
        opened = " open" if i == 0 else ""
        items.append(
            f'      <div class="faq-item{opened}">\n'
            f'        <button class="faq-question" aria-expanded="{"true" if i == 0 else "false"}">\n          {q}\n          {chevron}\n        </button>\n'
            f'        <div class="faq-answer"><p>{a}</p></div>\n      </div>'
        )
    return '<div class="faq-list page-faq">\n' + "\n".join(items) + "\n    </div>"


def related_html(slugs: list[str]) -> str:
    cards = []
    lookup = {s: (label, blurb) for s, label, blurb in USE_CASES}
    lookup.update({s: (label, "A step-by-step guide.") for s, label in GUIDES})
    for slug in slugs:
        label, blurb = lookup[slug]
        cards.append(f'      <a class="related-card" href="/{slug}/"><strong>{esc(label)}</strong><span>{esc(blurb)}</span></a>')
    return '<div class="related-grid">\n' + "\n".join(cards) + "\n    </div>"


def cta_html(heading: str, text: str) -> str:
    return (
        '<section class="section"><div class="container"><div class="cta-banner">\n'
        f"  <h2>{heading}</h2>\n  <p>{text}</p>\n"
        '  <div class="hero-actions"><a href="#" data-app-link class="btn btn-primary btn-lg">Start creating — free credits</a>'
        '<a href="/#pricing" class="btn btn-secondary btn-lg">See pricing</a></div>\n</div></div></section>'
    )


def page_html(
    *, slug: str, title: str, description: str, h1: str, lead: str, trail: list[tuple[str, str]], body: str,
    faq: list[tuple[str, str]] | None = None, related: list[str] | None = None,
    cta: tuple[str, str] = ("Ready to make your first video?", "Start with free credits — no subscription, no editing software."),
    article: bool = False, eyebrow: str = "",
) -> str:
    blocks = [breadcrumb_ld(trail)]
    if faq:
        blocks.append(faq_ld(faq))
    if article:
        blocks.append({
            "@context": "https://schema.org", "@type": "Article", "headline": h1, "description": description,
            "datePublished": UPDATED, "dateModified": UPDATED, "mainEntityOfPage": url(slug),
            "image": f"{SITE}/assets/og-image.png",
            "author": {"@type": "Organization", "name": "Quorvid", "url": SITE},
            "publisher": {"@type": "Organization", "name": "Quorvid", "url": SITE},
        })
    crumbs = " <span aria-hidden=\"true\">/</span> ".join(
        f'<a href="{"/" + s + "/" if s else "/"}">{esc(n)}</a>' if i < len(trail) - 1 else f"<span>{esc(n)}</span>"
        for i, (n, s) in enumerate(trail)
    )
    out = [head_html(title=title, description=description, slug=slug, og_type="article" if article else "website",
                     extra_jsonld=jsonld(*blocks)),
           '<body>\n<div class="bg-glow" aria-hidden="true"></div>\n\n', header_html(), "\n\n",
           '<main class="legal page">\n  <div class="container legal-wrap">\n    <article>\n',
           f'      <nav class="crumbs" aria-label="Breadcrumb">{crumbs}</nav>\n'
           + (f'      <span class="eyebrow">{esc(eyebrow)}</span>\n' if eyebrow else "")
           + f"      <h1>{h1}</h1>\n      <p class=\"legal-lead\">{lead}</p>\n"
           '      <div class="page-actions"><a href="#" data-app-link class="btn btn-primary">Start creating — free credits</a>'
           '<a href="/#pricing" class="btn btn-secondary">See pricing</a></div>\n',
           body, "\n"]
    if faq:
        out += ['      <h2>Frequently asked questions</h2>\n    ', faq_html(faq), "\n"]
    if related:
        out += ["      <h2>Related</h2>\n    ", related_html(related), "\n"]
    out += ["    </article>\n  </div>\n</main>\n\n", cta_html(*cta), "\n\n", footer_html(), "\n\n",
            '<script src="/js/config.js"></script>\n<script src="/js/main.js"></script>\n</body>\n</html>\n']
    return "".join(out)
