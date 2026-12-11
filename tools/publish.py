#!/usr/bin/env python3
"""Blogcikk-közzétevő — tothtamasepitesz.hu

A _cikkek/*.md fájlokból keresőoptimalizált cikkoldalakat készít, és frissíti
a blog.html listát, a sitemap.xml-t, az llms.txt-t és a feed.xml-t.

    python tools/publish.py            # ellenőrzés + generálás
    python tools/publish.py --check    # csak ellenőrzés, nem ír fájlt
    python tools/publish.py --date 2027-01-20   # "mai nap" felülírása (teszt)

Jövőbeli dátumú cikk nem jelenik meg, amíg a dátuma el nem érkezik.
Használat és a cikkfájl formátuma: tools/README.md
"""
import argparse
import datetime as dt
import hashlib
import html
import json
import re
import struct
import sys
import unicodedata
from pathlib import Path
from zoneinfo import ZoneInfo

import markdown

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "_cikkek"
STATE = ROOT / "tools" / "allapot.json"
CHANGED = ROOT / "tools" / ".valtozott-urlek.txt"
SITE = "https://tothtamasepitesz.hu"
SUFFIX = " | Tóth Tamás építész"
HONAP = ["január", "február", "március", "április", "május", "június", "július",
         "augusztus", "szeptember", "október", "november", "december"]
HONAP_R = ["jan.", "febr.", "márc.", "ápr.", "máj.", "jún.", "júl.", "aug.",
           "szept.", "okt.", "nov.", "dec."]
ARR = ('<svg class="arr" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
       'stroke-width="2"><path d="M7 17L17 7M9 7h8v8"/></svg>')
REQUIRED = ["title", "description", "date", "category", "keyword", "image",
            "image_alt", "excerpt"]


# ───────────────────────── segédfüggvények ─────────────────────────
def fold(s):
    """Ékezetek nélküli kisbetűs alak az összehasonlításhoz."""
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def stems(keyword):
    """Kulcsszó szótövei (a magyar ragozás miatt az utolsó betűk nélkül)."""
    return [w[:max(4, len(w) - 2)] for w in fold(keyword).split() if len(w) > 2]


def has_kw(text, keyword):
    t = fold(text)
    return all(st in t for st in stems(keyword))


def esc(s):
    return html.escape(s, quote=True)


def strip_tags(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s)).strip()


def webp_size(path):
    """WebP kép szélessége és magassága külső csomag nélkül."""
    d = path.read_bytes()[:40]
    if d[:4] != b"RIFF" or d[8:12] != b"WEBP":
        return None
    kind = d[12:16]
    if kind == b"VP8 ":
        w, h = struct.unpack("<HH", d[26:30])
        return w & 0x3FFF, h & 0x3FFF
    if kind == b"VP8L":
        b = struct.unpack("<I", d[21:25])[0]
        return (b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1
    if kind == b"VP8X":
        w = int.from_bytes(d[24:27], "little") + 1
        h = int.from_bytes(d[27:30], "little") + 1
        return w, h
    return None


def local_target_exists(href):
    """Belső hivatkozás célja létezik-e a tárolóban."""
    p = href.split("#")[0].split("?")[0]
    if not p or p == "/":
        return True
    t = ROOT / p.lstrip("/")
    return (t.is_file() or (t / "index.html").is_file()
            or (SRC / (p.strip("/") + ".md")).is_file())


# ───────────────────────── cikk beolvasása ─────────────────────────
class Article:
    def __init__(self, path):
        self.path = path
        self.slug = path.stem
        raw = path.read_text(encoding="utf-8")
        m = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
        if not m:
            raise ValueError("hiányzik a fejléc (--- ... ---)")
        self.meta = {}
        for line in m.group(1).splitlines():
            if line.strip() and not line.startswith("#"):
                k, _, v = line.partition(":")
                self.meta[k.strip()] = v.strip()
        self.body = m.group(2).strip()
        self.hash = hashlib.sha256(raw.encode()).hexdigest()[:16]
        self.errors, self.warnings = [], []
        self.date = None
        try:
            self.date = dt.date.fromisoformat(self.meta.get("date", ""))
        except ValueError:
            self.errors.append("a date mező formátuma ÉÉÉÉ-HH-NN legyen")
        self.url = f"{SITE}/{self.slug}/"

    # fejléc mezők
    def m(self, key):
        return self.meta.get(key, "")

    @property
    def title_tag(self):
        t = self.m("seo_title") or self.m("title")
        return t + SUFFIX if len(t + SUFFIX) <= 60 else t

    def split_faq(self):
        """A '## Gyakori kérdések' szakasz leválasztása kérdés–válasz párokra."""
        parts = re.split(r"^##\s+Gyakori kérdések.*$", self.body, maxsplit=1, flags=re.M)
        if len(parts) == 1:
            return self.body, "", []
        rest = re.split(r"^##\s+", parts[1], maxsplit=1, flags=re.M)
        after = ("## " + rest[1]) if len(rest) > 1 else ""
        faq = []
        for block in re.split(r"^###\s+", rest[0], flags=re.M)[1:]:
            q, _, a = block.partition("\n")
            a_html = markdown.markdown(a.strip())
            faq.append((q.strip(), a_html, strip_tags(a_html)))
        return parts[0], after, faq

    def render_body(self):
        main, after, faq = self.split_faq()
        md = lambda s: markdown.markdown(s, extensions=["tables", "sane_lists"])
        body = md(main)
        tail = md(after) if after else ""
        # H2 horgonyok + tartalomjegyzék
        toc = []

        def anchor(mo):
            text = strip_tags(mo.group(1))
            aid = re.sub(r"[^a-z0-9]+", "-", fold(text)).strip("-")
            toc.append((aid, text))
            return f'<h2 id="{aid}">{mo.group(1)}</h2>'

        body = re.sub(r"<h2>(.*?)</h2>", anchor, body)
        body = body.replace("<strong>", "<b>").replace("</strong>", "</b>")
        tail = tail.replace("<strong>", "<b>").replace("</strong>", "</b>")
        faq_html = ""
        if faq:
            items = "\n".join(
                f"<details><summary>{esc(q)}</summary>{a}</details>" for q, a, _ in faq)
            faq_html = ('<h2 id="gyakori-kerdesek">Gyakori kérdések</h2>\n'
                        f'<div class="faq">\n{items}\n</div>')
            toc.append(("gyakori-kerdesek", "Gyakori kérdések"))
        tail = re.sub(r"<h2>(.*?)</h2>", anchor, tail)
        toc_html = ""
        if len(toc) >= 3:
            lis = "".join(f'<li><a href="#{a}">{esc(t)}</a></li>' for a, t in toc)
            toc_html = f'<nav class="toc" aria-label="Tartalom"><p>Tartalom</p><ol>{lis}</ol></nav>'
        return body, faq_html, tail, toc_html, faq

    # ───────────── keresőoptimalizálási ellenőrzés ─────────────
    def lint(self):
        E, W = self.errors.append, self.warnings.append
        for k in REQUIRED:
            if not self.m(k):
                E(f"hiányzó fejlécmező: {k}")
        if self.errors:
            return
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", self.slug):
            E("a fájlnév csak ékezet nélküli kisbetűt, számot és kötőjelet tartalmazhat")
        if len(self.slug) > 60:
            W(f"hosszú URL ({len(self.slug)} karakter, javasolt legfeljebb 60)")
        if (ROOT / self.slug).exists() and not (ROOT / self.slug / ".generalt").exists():
            E("ilyen nevű mappa már létezik, és nem ez az eszköz készítette")
        tl = len(self.m("seo_title") or self.m("title"))
        if tl > 60:
            E(f"a cím {tl} karakter — a kereső kb. 60-nál levágja (adjon meg rövidebb seo_title-t)")
        elif tl < 25:
            W(f"rövid cím ({tl} karakter)")
        dl = len(self.m("description"))
        if not 110 <= dl <= 160:
            E(f"a description {dl} karakter — 110 és 160 között legyen")
        kw = self.m("keyword")
        if not has_kw(self.m("seo_title") or self.m("title"), kw):
            E(f"a fő kulcsszó („{kw}”) nincs a címben")
        if not has_kw(self.m("description"), kw):
            W(f"a fő kulcsszó („{kw}”) nincs a leírásban")
        if not has_kw(self.slug.replace("-", " "), kw):
            W(f"a fő kulcsszó („{kw}”) nincs az URL-ben")
        img = ROOT / self.m("image").lstrip("/")
        if not img.is_file():
            E(f"a kép nem található: {self.m('image')}")
        if re.search(r"^#\s", self.body, re.M):
            E("a törzsben ne legyen H1 (# ...) — a főcím a title mezőből készül")
        body, faq_html, tail, _, faq = self.render_body()
        full = body + tail
        text = strip_tags(full)
        words = len(text.split()) + sum(len(a.split()) for _, _, a in faq)
        if words < 600:
            E(f"a cikk {words} szó — legalább 600 legyen")
        first_p = re.search(r"<p>(.*?)</p>", body, re.S)
        if not first_p or not has_kw(strip_tags(first_p.group(1)), kw):
            W(f"a fő kulcsszó („{kw}”) nincs az első bekezdésben")
        h2 = re.findall(r"<h2[^>]*>(.*?)</h2>", full)
        if len(h2) < 3:
            E("legalább 3 alcím (## ...) kell")
        if not any(has_kw(strip_tags(h), kw) for h in h2):
            W("a fő kulcsszó egyik alcímben sem szerepel")
        links = re.findall(r'<a href="([^"]+)"', full)
        internal = [l for l in links if l.startswith("/")]
        for l in internal:
            if not local_target_exists(l):
                E(f"hibás belső hivatkozás: {l}")
            other = SRC / (l.split("#")[0].strip("/") + ".md")
            if other.is_file() and self.date:
                od = re.search(r"^date:\s*(\S+)", other.read_text(encoding="utf-8"), re.M)
                if od and od.group(1) > self.date.isoformat():
                    E(f"később megjelenő cikkre hivatkozik (404 lenne): {l}")
        if len(internal) < 3:
            E(f"{len(internal)} belső hivatkozás — legalább 3 kell (referencia, szolgáltatás, másik cikk)")
        for l in links:
            if not l.startswith(("/", "#", "https://", "mailto:", "tel:")):
                E(f"a hivatkozás /-rel vagy https://-sel kezdődjön: {l}")
        for tag in re.findall(r"<img[^>]*>", full):
            if not re.search(r'alt="[^"]+"', tag):
                E("kép alt szöveg nélkül")
        if len(faq) < 3:
            E("a „## Gyakori kérdések” szakaszban legalább 3 kérdés (### ...) kell")
        for q, _, a in faq:
            if len(a) < 40:
                W(f"nagyon rövid GYIK-válasz: {q}")


# ───────────────────────── HTML sablon ─────────────────────────
def page(a, related):
    body, faq_html, tail, toc_html, faq = a.render_body()
    d = a.date
    title, desc = a.m("title"), a.m("description")
    img_url = SITE + a.m("image")
    size = webp_size(ROOT / a.m("image").lstrip("/"))
    wh = f' width="{size[0]}" height="{size[1]}"' if size else ""
    modified = a.lastmod
    ld = [
        {"@context": "https://schema.org", "@type": "BlogPosting",
         "@id": a.url + "#cikk", "headline": title, "description": desc,
         "url": a.url, "mainEntityOfPage": a.url, "inLanguage": "hu",
         "image": img_url, "datePublished": d.isoformat(), "dateModified": modified,
         "articleSection": a.m("category"), "keywords": a.m("keyword"),
         "author": {"@type": "Person", "name": "Tóth Tamás", "jobTitle": "építész",
                    "url": SITE + "/rolam.html"},
         "publisher": {"@id": SITE + "/#iroda"}},
        {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Főoldal", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "Blog", "item": SITE + "/blog.html"},
            {"@type": "ListItem", "position": 3, "name": title, "item": a.url}]},
    ]
    if faq:
        ld.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q,
             "acceptedAnswer": {"@type": "Answer", "text": at}} for q, _, at in faq]})
    ld_html = "\n".join(
        '<script type="application/ld+json">' + json.dumps(x, ensure_ascii=False) + "</script>"
        for x in ld)
    rel = ""
    if related:
        lis = "\n".join(f'  <li><a href="{u}">{esc(t)}</a></li>' for u, t in related)
        rel = f"<h4>Kapcsolódó cikkek</h4>\n<ul>\n{lis}\n</ul>"
    updated = ""
    if modified != d.isoformat():
        md_ = dt.date.fromisoformat(modified)
        updated = f" · Frissítve: {md_.year}. {HONAP[md_.month - 1]} {md_.day}."
    return f"""<!DOCTYPE html>
<html lang="hu">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<!-- GENERÁLT FÁJL — ne szerkessze kézzel. Forrás: _cikkek/{a.slug}.md -->

<title>{esc(a.title_tag)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{a.url}">
<meta name="robots" content="index, follow, max-image-preview:large">
<meta name="author" content="Tóth Tamás építész">
<meta property="og:type" content="article">
<meta property="og:locale" content="hu_HU">
<meta property="og:site_name" content="Tóth Tamás építész">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{a.url}">
<meta property="og:image" content="{img_url}">
<meta property="article:published_time" content="{d.isoformat()}">
<meta property="article:modified_time" content="{modified}">
<meta name="twitter:card" content="summary_large_image">
<link rel="alternate" type="application/rss+xml" title="Tóth Tamás építész — Blog" href="/feed.xml">

<script type="application/ld+json">
{{
  "@context": "https://schema.org",
  "@type": "ProfessionalService",
  "@id": "https://tothtamasepitesz.hu/#iroda",
  "name": "Tóth Tamás építész",
  "description": "Modern, minimalista családi házak, társasházak, ipari és kereskedelmi épületek építészeti tervezése, valamint kivitelezés-menedzsment.",
  "url": "https://tothtamasepitesz.hu/",
  "telephone": "+36203182159",
  "email": "info@tothtamasepitesz.hu",
  "address": {{ "@type": "PostalAddress", "streetAddress": "Fóti út 61.", "addressLocality": "Dunakeszi", "postalCode": "2120", "addressCountry": "HU" }},
  "areaServed": ["Budapest", "Pest vármegye"],
  "founder": {{ "@type": "Person", "name": "Tóth Tamás", "jobTitle": "építész" }}
}}
</script>
{ld_html}
<link rel="preload" href="/fonts/Satoshi-Regular.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/Paralucent-Light.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/fonts/fonts.css">
<link rel="stylesheet" href="/css/style.css?v=12">
</head>
<body>
<header>
  <div class="nav">
    <a class="brand" href="/"><img src="/images/logo.png" alt="Tóth Tamás építész"></a>
    <nav id="mainnav">
      <a href="/rolam.html">Rólam</a>
      <a href="/szolgaltatasok.html">Szolgáltatások</a>
      <a href="/munkak.html">Referenciák</a>
      <a href="/blog.html" class="active">Blog</a>
      <a href="/gyik.html">GYIK</a>
    </nav>
    <a class="btn" href="/ajanlatkeres/">Konzultáció kérése {ARR}</a>
    <button class="menu-btn" aria-label="Menü">Menü</button>
  </div>
</header>

<main>
<article>
<section class="page-hero wrap">
  <p class="upper"><a href="/blog.html" style="color:inherit;text-decoration:none">Blog</a> · {esc(a.m("category"))}</p>
  <h1 class="page-title">{esc(title)}</h1>
  <p class="description">{esc(desc)}</p>
</section>

<section class="wrap reveal" style="padding-top:36px">
  <div class="prose">
    <p class="artdate">Publikálva: <time datetime="{d.isoformat()}">{d.year}. {HONAP[d.month - 1]} {d.day}.</time>{updated} · Szerző: <a href="/rolam.html">Tóth Tamás építész</a></p>
    <img class="arthero" src="{a.m("image")}" alt="{esc(a.m("image_alt"))}"{wh} fetchpriority="high">
{toc_html}
{body}
{faq_html}
{tail}
<p>Ha a saját telkére vagy projektjére szabott választ szeretne, kérjen ajánlatot:<br>
<a class="tlink" style="margin-top:10px" href="/ajanlatkeres/">Ajánlatot kérek tervezésre {ARR}</a></p>
{rel}
  </div>
  <p style="margin-top:44px"><a class="tlink" href="/blog.html">Vissza a bloghoz {ARR}</a></p>
</section>
</article>

<section class="wrap reveal" style="padding:0">
  <div class="cta-band">
    <div><h2>Kérdése van a saját projektjéhez?</h2><p>A cikkek általánosan segítenek — a konkrét telkére szabott választ konzultáción kapja meg.</p></div>
    <a class="btn" href="/ajanlatkeres/">Konzultáció kérése {ARR}</a>
  </div>
</section>

</main>
<!-- ═════════════════════════ LÁBLÉC ═════════════════════════ -->
<footer>
  <div class="footgrid">
    <div>
      <p class="footbrand">Tóth Tamás <sup style="font-size:.5em;color:rgba(255,255,255,.6)">ÉPÍTÉSZ</sup></p>
      <p>Modern, minimalista épületek tervezése és kivitelezés-menedzsment — Budapest és Pest vármegye.</p>
    </div>
    <div>
      <h4>Oldalak</h4>
      <a href="/rolam.html">Rólam</a>
      <a href="/szolgaltatasok.html">Szolgáltatások</a>
      <a href="/munkak.html">Referenciák</a>
      <a href="/blog.html">Blog</a>
      <a href="/gyik.html">GYIK</a>
      <a href="/kapcsolat.html">Kapcsolat</a>
      <a href="/adatkezelesi-tajekoztato/">Adatkezelés</a>
    </div>
    <div>
      <h4>Közösségi média</h4>
      <a href="https://www.facebook.com/tothtamasepitesz/">Facebook</a>
      <a href="https://www.instagram.com/tothtamasepitesz/">Instagram</a>
      <a href="https://www.youtube.com/@tothtamasepitesz">YouTube</a>
      <a href="https://www.tiktok.com/@tothtamasepitesz">TikTok</a>
    </div>
  </div>
  <div class="copy">
    <span>© <span id="yr">{d.year}</span> Tóth Tamás építész — Minden jog fenntartva</span>
    <span>2120 Dunakeszi, Fóti út 61. · +36 (20) 318-2159 · MÉK: É 13-1211</span>
  </div>
</footer>

<script src="/js/site.js?v=10"></script>
<script src="/js/analytics.js?v=2" defer></script>
</body>
</html>
"""


# ───────────────────── közös fájlok frissítése ─────────────────────
def between(text, name, new, comment=("<!--", "-->")):
    """A START/END jelölők közti rész cseréje; hibát jelez, ha hiányoznak."""
    s = f"{comment[0]} AUTO:{name}:START {comment[1]}".strip()
    e = f"{comment[0]} AUTO:{name}:END {comment[1]}".strip()
    if s not in text or e not in text:
        raise SystemExit(f"HIBA: hiányzik az AUTO:{name} jelölő")
    pre, rest = text.split(s, 1)
    _, post = rest.split(e, 1)
    return pre + s + "\n" + new + e + post


def update_blog(live):
    p = ROOT / "blog.html"
    cards = ""
    for a in live:
        d = a.date
        cards += f"""    <a class="post" href="/{a.slug}/">
      <span class="upper">{esc(a.m("category"))} · {d.year}. {HONAP_R[d.month - 1]} {d.day}.</span>
      <h3>{esc(a.m("title"))}</h3>
      <p>{esc(a.m("excerpt"))}</p>
      <span class="tlink">Tovább {ARR}</span>
    </a>
"""
    return p, between(p.read_text(encoding="utf-8"), "POSTS", cards + "    ")


def update_sitemap(live, today, blog_changed):
    p = ROOT / "sitemap.xml"
    t = p.read_text(encoding="utf-8")
    block = "".join(
        f"  <url><loc>{a.url}</loc><lastmod>{a.lastmod}</lastmod><priority>0.7</priority></url>\n"
        for a in live)
    t = between(t, "CIKKEK", block + "  ")
    if blog_changed:
        t = re.sub(r"(<loc>" + re.escape(SITE) + r"/blog\.html</loc><lastmod>)[^<]*",
                   r"\g<1>" + today.isoformat(), t)
    return p, t


def update_llms(live):
    p = ROOT / "llms.txt"
    lines = "".join(f"- [{a.m('title')}]({a.url}): {a.m('excerpt')}\n" for a in live)
    return p, between(p.read_text(encoding="utf-8"), "CIKKEK", lines)


def build_feed(live):
    items = ""
    for a in live[:20]:
        pub = dt.datetime.combine(a.date, dt.time(8), ZoneInfo("Europe/Budapest"))
        items += f"""  <item>
    <title>{esc(a.m("title"))}</title>
    <link>{a.url}</link>
    <guid isPermaLink="true">{a.url}</guid>
    <pubDate>{pub.strftime("%a, %d %b %Y %H:%M:%S %z")}</pubDate>
    <description>{esc(a.m("description"))}</description>
  </item>
"""
    return ROOT / "feed.xml", f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>Tóth Tamás építész — Blog</title>
  <link>{SITE}/blog.html</link>
  <description>Hasznos írások építkezőknek: árak, tervfázisok, engedélyezés, telekválasztás.</description>
  <language>hu</language>
  <atom:link href="{SITE}/feed.xml" rel="self" type="application/rss+xml"/>
{items}</channel>
</rss>
"""


# ───────────────────────────── fő program ─────────────────────────────
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="csak ellenőrzés")
    ap.add_argument("--date", help="mai nap felülírása (ÉÉÉÉ-HH-NN)")
    args = ap.parse_args()
    today = (dt.date.fromisoformat(args.date) if args.date
             else dt.datetime.now(ZoneInfo("Europe/Budapest")).date())

    arts, failed = [], False
    for path in sorted(SRC.glob("*.md")):
        try:
            a = Article(path)
            a.lint()
        except ValueError as ex:
            print(f"✗ {path.name}: {ex}")
            failed = True
            continue
        arts.append(a)
        mark = "✗" if a.errors else ("!" if a.warnings else "✓")
        when = "" if not a.date or a.date <= today else f"  (ütemezve: {a.date})"
        print(f"{mark} {path.name}{when}")
        for e in a.errors:
            print(f"    HIBA: {e}")
        for w in a.warnings:
            print(f"    figyelmeztetés: {w}")
        failed |= bool(a.errors)
    if failed:
        print("\nA közzététel leállt: javítsa a fenti hibákat.")
        return 1
    if args.check:
        print("\nEllenőrzés rendben.")
        return 0

    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    live = sorted((a for a in arts if a.date <= today), key=lambda a: a.date, reverse=True)
    changed = []
    for a in live:
        old = state.get(a.slug)
        if old is None:
            a.lastmod = a.date.isoformat()
            changed.append(a.url)
        elif old["hash"] != a.hash:
            a.lastmod = max(today, a.date).isoformat()
            changed.append(a.url)
        else:
            a.lastmod = old["lastmod"]
        state[a.slug] = {"hash": a.hash, "lastmod": a.lastmod}
    new_list = any(u for u in changed)

    # visszavont (törölt vagy későbbre tett) cikkek mappáinak eltávolítása
    live_slugs = {a.slug for a in live}
    for slug in [s for s in state if s not in live_slugs]:
        d = ROOT / slug
        if (d / ".generalt").exists():
            for f in d.iterdir():
                f.unlink()
            d.rmdir()
        del state[slug]
        new_list = True
        print(f"– visszavonva: /{slug}/")

    for a in live:
        related = [(f"/{b.slug}/", b.m("title")) for b in live if b is not a][:3]
        for extra in a.m("related").split(","):
            extra = extra.strip()
            if extra and local_target_exists(extra):
                f = ROOT / extra.strip("/") / "index.html"
                mt = re.search(r"<h1[^>]*>(.*?)</h1>", f.read_text(encoding="utf-8"), re.S)
                if mt:
                    related.append((extra, strip_tags(mt.group(1))))
        out = ROOT / a.slug
        out.mkdir(exist_ok=True)
        (out / ".generalt").write_text(f"Forrás: _cikkek/{a.slug}.md\n", encoding="utf-8")
        (out / "index.html").write_text(page(a, related), encoding="utf-8")

    for p, text in (update_blog(live), update_sitemap(live, today, new_list),
                    update_llms(live), build_feed(live)):
        p.write_text(text, encoding="utf-8")
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                     encoding="utf-8")
    if changed:
        changed.append(SITE + "/blog.html")
    CHANGED.write_text("\n".join(changed) + ("\n" if changed else ""), encoding="utf-8")
    print(f"\nÉlő cikkek: {len(live)} · ütemezve: {len(arts) - len(live)} · "
          f"új vagy módosult oldal: {max(0, len(changed) - 1)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
