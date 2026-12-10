"""Static checks over the built website folder: links, anchors, canonicals, structured data, sitemap, headings."""
import json, re, sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "website"
SITE = "https://quorvid.com"
problems = []


class P(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids, self.ld, self.h1, self.imgs, self._ld = [], set(), [], 0, [], False
        self.canonical = self.robots = self.title = None
        self._title = False

    def handle_starttag(self, tag, a):
        a = dict(a)
        if "id" in a: self.ids.add(a["id"])
        if tag in ("a", "link") and a.get("href"): self.links.append(("href", a["href"], tag, a))
        if tag in ("script", "img") and a.get("src"): self.links.append(("src", a["src"], tag, a))
        if tag == "img": self.imgs.append(a)
        if tag == "h1": self.h1 += 1
        if tag == "link" and a.get("rel") == "canonical": self.canonical = a.get("href")
        if tag == "meta" and a.get("name") == "robots": self.robots = a.get("content")
        if tag == "script" and a.get("type") == "application/ld+json": self._ld = True; self.ld.append("")
        if tag == "title": self._title = True

    def handle_endtag(self, tag):
        if tag == "script": self._ld = False
        if tag == "title": self._title = False

    def handle_data(self, d):
        if self._ld: self.ld[-1] += d
        if self._title: self.title = (self.title or "") + d


def parse(path):
    p = P(); p.feed(path.read_text(encoding="utf-8")); return p


pages = {f: parse(f) for f in ROOT.rglob("*.html")}


def resolve(src_file, href):
    href = href.split("?")[0]
    path, _, frag = href.partition("#")
    if href.startswith("/"):
        target = ROOT / path.lstrip("/")
    elif path == "":
        target = src_file
    else:
        target = (src_file.parent / path).resolve()
    if target.is_dir(): target = target / "index.html"
    return target, frag


for f, p in pages.items():
    rel = f.relative_to(ROOT).as_posix()
    for kind, href, tag, attrs in p.links:
        if href.startswith(("mailto:", "http://", "https://", "data:")): continue
        if href == "#" and "data-app-link" in attrs: continue
        if href == "#": problems.append(f"{rel}: bare # link"); continue
        target, frag = resolve(f, href)
        if not target.exists():
            problems.append(f"{rel}: broken {kind} {href}")
        elif frag and target.suffix == ".html":
            tp = pages.get(target) or parse(target)
            if frag not in tp.ids: problems.append(f"{rel}: missing anchor {href}")
        if href.endswith(".html") and not href.startswith("/404"): problems.append(f"{rel}: internal .html link {href}")
    # canonical must equal the page's own address
    if rel != "404.html":
        expect = SITE + "/" + ("" if rel == "index.html" else rel[: -len("index.html")])
        if p.canonical != expect: problems.append(f"{rel}: canonical {p.canonical} != {expect}")
    if p.h1 != 1: problems.append(f"{rel}: {p.h1} h1")
    for raw in p.ld:
        try: json.loads(raw)
        except Exception as e: problems.append(f"{rel}: bad JSON-LD ({e})")
    for img in p.imgs:
        if not img.get("alt"): problems.append(f"{rel}: image without alt {img.get('src')}")
    if rel != "404.html" and "config.js" not in (ROOT / rel).read_text(encoding="utf-8"):
        problems.append(f"{rel}: missing config.js")

# sitemap vs files
sm = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
urls = re.findall(r"<loc>(.*?)</loc>", sm)
for u in urls:
    path = u[len(SITE):]
    f = ROOT / (path.lstrip("/") + ("index.html" if path.endswith("/") else ""))
    if not f.exists(): problems.append(f"sitemap: {u} has no file")
indexable = [f.relative_to(ROOT).as_posix() for f, p in pages.items() if f.name != "404.html" and not (p.robots or "").startswith("noindex")]
for rel in indexable:
    u = SITE + "/" + ("" if rel == "index.html" else rel[: -len("index.html")])
    if u not in urls: problems.append(f"sitemap missing {u}")
if "Sitemap:" not in (ROOT / "robots.txt").read_text(): problems.append("robots.txt has no Sitemap line")

print(f"{len(pages)} pages, {len(urls)} sitemap urls, {sum(len(p.ld) for p in pages.values())} JSON-LD blocks")
print("PROBLEMS:" if problems else "ALL SITE CHECKS PASSED")
for x in problems: print(" -", x)
sys.exit(1 if problems else 0)
