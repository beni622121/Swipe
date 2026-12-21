#!/usr/bin/env python3
"""Swipe static site builder. Standard library only.

content/posts/*.json  -> article pages, home, categories, RSS, sitemap
content/settings.json -> site name and tagline
static/               -> copied as is (styles, scripts, /admin editor, /uploads)

Usage: python build.py [--base /swipe] [--url https://example.com/swipe]
"""
import argparse, datetime as dt, hashlib, html, json, pathlib, re, shutil, sys

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "_site"
UB = dt.timezone(dt.timedelta(hours=8))

CATS = [
    ("politics", "Улс төр", "#3d7bff"),
    ("youth", "Залуучууд", "#ff4fa3"),
    ("trading", "Арилжаа", "#c6ff3d"),
    ("economy", "Эдийн засаг", "#19c39c"),
    ("society", "Нийгэм", "#ff7a3d"),
    ("sport", "Спорт", "#ff3b30"),
    ("tech", "Технологи", "#9b6bff"),
    ("culture", "Соёл", "#ffb020"),
]
CM = {c[0]: c for c in CATS}

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="")
ap.add_argument("--url", default="")
args = ap.parse_args()
BASE = args.base.rstrip("/")
URL = (args.url or BASE).rstrip("/")

e = lambda s: html.escape(str(s if s is not None else ""), quote=True)
cat = lambda k: CM.get(k, CATS[0])


def load_json(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as ex:  # a broken file must not break the whole site
        print(f"warning: skipped {p.name}: {ex}", file=sys.stderr)
        return default


SET = load_json(ROOT / "content/settings.json", {})
NAME = SET.get("name") or "Swipe"
TAG = SET.get("tagline") or "Мэдээг шинэ өнцгөөс"
FB = (SET.get("facebook") or "").strip()
FOLLOW = (f'<aside class="follow"><div><b>Өдөр бүрийн мэдээг алгасахгүй</b><span>Swipe-ийг Facebook-т дагаарай — шинэ мэдээ шууд таны хананд.</span></div>'
          f'<a class="btn pri" href="{FB}" target="_blank" rel="noopener">👍 Facebook-т дагах</a></aside>') if FB else ""
GA4 = str(SET.get("ga4") or "").strip()
GOAT = str(SET.get("goatcounter") or "").strip()
ADS = load_json(ROOT / "content/ads.json", {}) or {}


def parse_date(s):
    try:
        d = dt.datetime.fromisoformat(str(s).strip().replace("Z", "+00:00"))
    except Exception:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=UB)
    return d.astimezone(UB)


def fmt(d):
    return f"{d.year} оны {d.month}-р сарын {d.day}" if d else ""


def fmt_t(d):
    return f"{fmt(d)}, {d:%H:%M}" if d else ""


def link(path):
    return f"{BASE}{path}"


def safe_url(u):
    u = html.unescape(u).strip()
    if u.startswith(("https://", "http://")):
        return e(u)
    if u.startswith("/"):
        return e(BASE + u)
    return ""


# ---------- embeds (official posts stay on their own servers) ----------
EMBED_SCRIPTS = set()


def embed(url):
    u = html.unescape(str(url or "")).strip()
    if not re.match(r"^https://", u):
        return ""
    q = e(u)
    m = re.match(r"^https://(?:www\.|m\.)?(?:youtube\.com/(?:watch\?v=|shorts/|live/)|youtu\.be/)([\w-]{6,20})", u)
    if m:
        return (f'<div class="emb emb-yt"><iframe src="https://www.youtube-nocookie.com/embed/{m.group(1)}" title="YouTube" loading="lazy" '
                'allow="encrypted-media; picture-in-picture" allowfullscreen></iframe></div>')
    if re.match(r"^https://(?:www\.)?instagram\.com/(?:p|reel|tv)/[\w-]+", u):
        EMBED_SCRIPTS.add('<script async src="https://www.instagram.com/embed.js"></script>')
        return f'<div class="emb"><blockquote class="instagram-media" data-instgrm-permalink="{q}" data-instgrm-version="14"><a href="{q}" rel="noopener">Instagram пост үзэх</a></blockquote></div>'
    if re.match(r"^https://(?:www\.)?(?:x|twitter)\.com/\w+/status/\d+", u):
        EMBED_SCRIPTS.add('<script async src="https://platform.twitter.com/widgets.js"></script>')
        tw = q.replace("https://x.com/", "https://twitter.com/")
        return f'<div class="emb"><blockquote class="twitter-tweet" data-theme="dark"><a href="{tw}" rel="noopener">X пост үзэх</a></blockquote></div>'
    if re.match(r"^https://(?:www\.)?tiktok\.com/@[\w.]+/video/\d+", u):
        vid = u.rstrip("/").split("/")[-1].split("?")[0]
        EMBED_SCRIPTS.add('<script async src="https://www.tiktok.com/embed.js"></script>')
        return f'<div class="emb"><blockquote class="tiktok-embed" cite="{q}" data-video-id="{e(vid)}"><a href="{q}" rel="noopener">TikTok бичлэг үзэх</a></blockquote></div>'
    if re.match(r"^https://(?:www\.|m\.)?facebook\.com/", u):
        import urllib.parse as up
        src = "https://www.facebook.com/plugins/post.php?href=" + up.quote(u, safe="") + "&show_text=true&width=500"
        if "/videos/" in u or "/reel/" in u or "watch" in u:
            src = "https://www.facebook.com/plugins/video.php?href=" + up.quote(u, safe="") + "&show_text=false&width=560"
        return f'<div class="emb emb-fb"><iframe src="{e(src)}" title="Facebook" loading="lazy" scrolling="no" allow="encrypted-media; picture-in-picture" allowfullscreen></iframe></div>'
    return ""


# ---------- minimal markdown ----------
def inline(s):
    s = re.sub(r"\\([\\`*_{}\[\]()#+\-.!>])", r"\1", s)
    s = e(s)

    def img(m):
        u = safe_url(m.group(2))
        return f'<img src="{u}" alt="{m.group(1)}" loading="lazy">' if u else ""

    def a(m):
        u = safe_url(m.group(2))
        return f'<a href="{u}" rel="noopener">{m.group(1)}</a>' if u else m.group(1)

    s = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+&quot;.*?&quot;)?\)", img, s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+&quot;.*?&quot;)?\)", a, s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"__(.+?)__", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
    s = re.sub(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)", r"<em>\1</em>", s)
    return s


def markdown(text):
    out, para, lst, quote = [], [], None, []

    def flush():
        nonlocal para, lst, quote
        if para:
            out.append("<p>" + " ".join(inline(x) for x in para) + "</p>")
        if lst:
            tag, items = lst
            out.append(f"<{tag}>" + "".join(f"<li>{inline(i)}</li>" for i in items) + f"</{tag}>")
        if quote:
            out.append("<blockquote>" + markdown("\n".join(quote)) + "</blockquote>")
        para, lst, quote = [], None, []

    for raw in str(text or "").replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        s = line.strip()
        if not s:
            flush(); continue
        if quote and not s.startswith(">"):
            flush()
        if re.fullmatch(r"https://\S+", s) and embed(s):
            flush(); out.append(embed(s)); continue
        m = re.match(r"^(#{1,6})\s+(.*)$", s)
        if m:
            flush()
            lvl = min(len(m.group(1)) + 1, 4)
            out.append(f"<h{lvl}>{inline(m.group(2))}</h{lvl}>"); continue
        if s.startswith(">"):
            if para or lst: flush()
            quote.append(re.sub(r"^>\s?", "", s)); continue
        if re.match(r"^(-{3,}|\*{3,})$", s):
            flush(); out.append("<hr>"); continue
        m = re.match(r"^([-*+]|\d+[.)])\s+(.*)$", s)
        if m:
            tag = "ol" if m.group(1)[0].isdigit() else "ul"
            if para or (lst and lst[0] != tag): flush()
            if not lst: lst = (tag, [])
            lst[1].append(m.group(2)); continue
        if lst: flush()
        para.append(s)
    flush()
    return "\n".join(out)


def plain(text, n=160):
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", str(text or ""))
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[#>*_`]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


# ---------- art ----------
def hsh(s):
    return int(hashlib.md5(str(s).encode()).hexdigest()[:8], 16)


def art(pid, col):
    h = hsh(pid); x = 80 + h % 240; y = 50 + (h >> 4) % 90; r = 40 + (h >> 7) % 40; k = f"g{h}"
    lines = "".join(f'<line x1="{200+(i-4)*12}" y1="140" x2="{200+(i-4)*110}" y2="250" stroke="#fff" stroke-opacity=".12"/>' for i in range(9))
    lines += "".join(f'<line x1="0" y1="{150+i*i*5}" x2="400" y2="{150+i*i*5}" stroke="#fff" stroke-opacity=".1"/>' for i in range(5))
    return (f'<svg viewBox="0 0 400 250" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><defs>'
            f'<linearGradient id="{k}b" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#070b1a"/><stop offset=".6" stop-color="{col}" stop-opacity=".55"/><stop offset="1" stop-color="#070b1a"/></linearGradient>'
            f'<radialGradient id="{k}o" cx=".35" cy=".3" r=".75"><stop offset="0" stop-color="#fff"/><stop offset=".35" stop-color="{col}"/><stop offset="1" stop-color="#070b1a"/></radialGradient>'
            f'<radialGradient id="{k}h"><stop offset="0" stop-color="{col}" stop-opacity=".7"/><stop offset="1" stop-color="{col}" stop-opacity="0"/></radialGradient></defs>'
            f'<rect width="400" height="250" fill="url(#{k}b)"/>{lines}<circle cx="{x}" cy="{y}" r="{r*2.2:.0f}" fill="url(#{k}h)"/>'
            f'<ellipse cx="{x}" cy="{y+r+30}" rx="{r*.9:.0f}" ry="{r*.16:.0f}" fill="#000" opacity=".45"/>'
            f'<circle cx="{x}" cy="{y}" r="{r}" fill="url(#{k}o)"/><circle cx="{x+r*1.9:.0f}" cy="{y+r*.6:.0f}" r="{r*.28:.0f}" fill="url(#{k}o)"/></svg>')


# ---------- designed covers ----------
def _rng(seed):
    x = hsh(seed) or 1
    def r():
        nonlocal x
        x = (x * 1103515245 + 12345) & 0x7FFFFFFF
        return x / 0x7FFFFFFF
    return r


def motif(kind, col, r, k):
    W, H = 1200, 750
    if kind == "youth":
        g = "".join(f'<line x1="{600+(i-10)*14}" y1="430" x2="{600+(i-10)*170}" y2="{H}" stroke="{col}" stroke-opacity=".55" stroke-width="2"/>' for i in range(21))
        g += "".join(f'<line x1="0" y1="{430+i*i*4.2:.0f}" x2="{W}" y2="{430+i*i*4.2:.0f}" stroke="{col}" stroke-opacity="{.15+i*.04:.2f}" stroke-width="2"/>' for i in range(1, 12))
        g += f'<circle cx="1040" cy="150" r="120" fill="none" stroke="#5ff2ff" stroke-width="4" opacity=".7"/><circle cx="1040" cy="150" r="70" fill="none" stroke="#5ff2ff" stroke-width="2" opacity=".5"/>'
        g += '<path d="M1040 0v90M1040 210v90M890 150h90M1100 150h90" stroke="#5ff2ff" stroke-width="4" opacity=".7"/>'
        g += "".join(f'<line x1="{r()*W:.0f}" y1="{r()*380:.0f}" x2="{r()*W+260:.0f}" y2="{r()*380-90:.0f}" stroke="#fff" stroke-opacity=".12" stroke-width="{1+r()*3:.1f}"/>' for _ in range(14))
        return g
    if kind == "trading":
        g, y = "", 470
        for i in range(22):
            o = y; y = max(160, min(640, y + (r() - .55) * 90)); hi = min(o, y) - r() * 50; lo = max(o, y) + r() * 50
            up = y < o; cc = "#c6ff3d" if up else "#ff3b30"; x = 30 + i * 54
            g += f'<line x1="{x+14}" y1="{hi:.0f}" x2="{x+14}" y2="{lo:.0f}" stroke="{cc}" stroke-width="3" opacity=".7"/><rect x="{x}" y="{min(o,y):.0f}" width="28" height="{max(abs(o-y),4):.0f}" fill="{cc}" opacity=".75"/>'
        g += "".join(f'<line x1="0" y1="{120+i*110}" x2="1200" y2="{120+i*110}" stroke="#fff" stroke-opacity=".07"/>' for i in range(6))
        return g
    if kind == "sport":
        g = "".join(f'<polygon points="{150+i*300},0 {60+i*300},{H} {260+i*300},{H}" fill="url(#{k}beam)" opacity=".5"/>' for i in range(4))
        g += f'<ellipse cx="600" cy="760" rx="700" ry="230" fill="none" stroke="#fff" stroke-opacity=".25" stroke-width="3"/><ellipse cx="600" cy="760" rx="180" ry="70" fill="none" stroke="#fff" stroke-opacity=".25" stroke-width="3"/><line x1="600" y1="530" x2="600" y2="{H}" stroke="#fff" stroke-opacity=".25" stroke-width="3"/>'
        return g
    if kind == "economy":
        pts, y = [], 560
        for i in range(13):
            y = max(120, min(640, y - (r() * 90 - 30)))
            pts.append(f"{i*100},{y:.0f}")
        g = "".join(f'<rect x="{40+i*100}" y="{H-60-r()*260:.0f}" width="50" height="400" fill="#fff" opacity=".07"/>' for i in range(12))
        g += f'<polyline points="{" ".join(pts)}" fill="none" stroke="{col}" stroke-width="7" stroke-linejoin="round" filter="url(#{k}glow)"/>'
        return g
    if kind == "politics":
        g = "".join(f'<rect x="{80+i*110}" y="330" width="46" height="300" fill="#fff" opacity=".1"/>' for i in range(10))
        g += '<polygon points="40,330 600,170 1160,330" fill="#fff" opacity=".08"/><rect x="20" y="630" width="1160" height="30" fill="#fff" opacity=".1"/>'
        return g
    if kind == "tech":
        g = ""
        for _ in range(16):
            x, y = r() * W, r() * H
            x2 = x + (r() - .5) * 500
            g += f'<path d="M{x:.0f} {y:.0f}H{x2:.0f}V{y+(r()-.5)*300:.0f}" fill="none" stroke="{col}" stroke-opacity=".5" stroke-width="3"/><circle cx="{x:.0f}" cy="{y:.0f}" r="7" fill="{col}"/>'
        return g
    if kind == "culture":
        return "".join(f'<rect x="{900-i*46}" y="{220-i*46}" width="{i*92}" height="{i*92}" transform="rotate(45 900 220)" fill="none" stroke="{col}" stroke-opacity="{.55-i*.05:.2f}" stroke-width="3"/>' for i in range(1, 10))
    g = "".join(f'<rect x="{i*80}" y="{H-120-r()*300:.0f}" width="72" height="600" fill="#fff" opacity="{.05+r()*.07:.2f}"/>' for i in range(16))
    g += "".join(f'<rect x="{r()*W:.0f}" y="{350+r()*380:.0f}" width="10" height="14" fill="#ffd27a" opacity=".55"/>' for _ in range(40))
    return g


def cover(p):
    c = cat(p.get("cat")); col = c[2]; k = f"c{hsh(p['id'])}"; r = _rng(p["id"])
    big = str(p.get("coverText") or "").strip()[:14]
    kick = str(p.get("coverKicker") or c[1]).strip()[:40]
    fs = 300 if len(big) <= 3 else max(110, int(1050 / max(len(big), 1)))
    hues = {"youth": ("#2a0a3a", "#ff4fa3"), "trading": ("#0b1f06", "#7bd63a"), "sport": ("#2a0608", col), "economy": ("#03201a", col),
            "politics": ("#06143a", col), "tech": ("#140a33", col), "culture": ("#2a1a02", col), "society": ("#2a1206", col)}
    bg1, bg2 = hues.get(c[0], ("#070b1a", col))
    txt = (f'<text x="600" y="{500 if fs >= 300 else 470}" text-anchor="middle" font-family="Unbounded,Golos Text,sans-serif" font-weight="800" font-size="{fs}" '
           f'fill="#fff" letter-spacing="-6" filter="url(#{k}glow)">{e(big)}</text>') if big else ""
    return (f'<svg viewBox="0 0 1200 750" preserveAspectRatio="xMidYMid slice" role="img" aria-label="{e(p.get("title"))}"><defs>'
            f'<linearGradient id="{k}bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#070b1a"/><stop offset=".55" stop-color="{bg1}"/><stop offset="1" stop-color="{bg2}" stop-opacity=".9"/></linearGradient>'
            f'<radialGradient id="{k}sun" cx=".75" cy=".25" r=".6"><stop offset="0" stop-color="{bg2}" stop-opacity=".55"/><stop offset="1" stop-color="{bg2}" stop-opacity="0"/></radialGradient>'
            f'<linearGradient id="{k}beam" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".5"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
            f'<filter id="{k}glow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="10" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
            f'<filter id="{k}n"><feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2"/><feColorMatrix values="0 0 0 0 1 0 0 0 0 1 0 0 0 0 1 0 0 0 .06 0"/></filter></defs>'
            f'<rect width="1200" height="750" fill="url(#{k}bg)"/><rect width="1200" height="750" fill="url(#{k}sun)"/>{motif(c[0], col, r, k)}'
            f'<rect width="1200" height="750" filter="url(#{k}n)"/>'
            f'<text x="600" y="{170 if big else 390}" text-anchor="middle" font-family="Unbounded,Golos Text,sans-serif" font-weight="700" font-size="{40 if big else 64}" fill="{col if c[0] != "youth" else "#5ff2ff"}" letter-spacing="4">{e(kick.upper())}</text>'
            f'{txt}<rect x="0" y="736" width="1200" height="14" fill="{col}"/></svg>')


def picture(p):
    u = safe_url(p.get("image") or "")
    if u:
        return f'<img src="{u}" alt="{e(p.get("imageAlt") or "")}" loading="lazy" referrerpolicy="no-referrer">'
    return cover(p)


# ---------- load posts ----------
posts = []
for f in sorted((ROOT / "content/posts").glob("*.json")):
    p = load_json(f, None)
    if not isinstance(p, dict) or not p.get("title") or p.get("draft"):
        continue
    if not re.fullmatch(r"[A-Za-z0-9_-]+", f.stem):
        print(f"warning: skipped {f.name}: file name must be latin letters, digits, - or _", file=sys.stderr)
        continue
    p["id"] = f.stem
    p["d"] = parse_date(p.get("date")) or dt.datetime.fromtimestamp(f.stat().st_mtime, UB)
    p["u"] = parse_date(p.get("updated"))
    if p["d"] > dt.datetime.now(UB) + dt.timedelta(minutes=5):
        continue  # scheduled for later
    if p.get("cat") not in CM:
        p["cat"] = "society"
    posts.append(p)
posts.sort(key=lambda p: p["d"], reverse=True)


# ---------- templates ----------
def ad(slot):
    """Render an ad slot from content/ads.json if it is switched on and not expired."""
    a = ADS.get(slot) or {}
    if not a.get("active") or not a.get("image"):
        return ""
    until = parse_date(a.get("until")) if a.get("until") else None
    if until and until < dt.datetime.now(UB):
        return ""
    img = safe_url(a["image"])
    href = safe_url(a.get("link") or "")
    if not img:
        return ""
    inner = f'<img src="{img}" alt="{e(a.get("alt") or a.get("advertiser") or "Сурталчилгаа")}" loading="lazy">'
    if href:
        inner = f'<a href="{href}" target="_blank" rel="sponsored noopener">{inner}</a>'
    return f'<aside class="ad ad-{e(slot)} rv"><span class="adl">Сурталчилгаа</span>{inner}</aside>'


def analytics():
    out = ""
    if re.fullmatch(r"(G|GT|GTM)-[A-Z0-9]{4,20}", GA4):
        cfg = f"gtag('config','{GA4}');" if GA4.startswith("G-") else ""
        out += (f'<script async src="https://www.googletagmanager.com/gtag/js?id={GA4}"></script>'
                f"<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments)}}gtag('js',new Date());{cfg}</script>")
    if re.fullmatch(r"[a-z0-9-]{2,40}", GOAT):
        out += f'<script data-goatcounter="https://{GOAT}.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>'
    return out


def kick(p):
    c = cat(p["cat"])
    sp = '<span class="spon">Ивээн тэтгэсэн</span>' if p.get("sponsored") else ""
    return f'<div class="kick" style="--c:{c[2]}">{e(c[1])}<time datetime="{p["d"].isoformat()}">{fmt(p["d"])}</time>{sp}</div>'


def card(p):
    return (f'<a class="card" href="{link("/a/" + p["id"] + "/")}"><div class="art">{picture(p)}</div>'
            f'<div class="ct">{kick(p)}<h3>{e(p["title"])}</h3><p>{e(p.get("dek") or plain(p.get("body"), 140))}</p></div></a>')


def page(title, desc, body, path, cls="", og_img=""):
    canon = URL + path
    full = e(title + (" · " + NAME if title != NAME else ""))
    nav = f'<a href="{link("/")}" class="{"on" if path == "/" else ""}">Нүүр</a>' + "".join(
        f'<a href="{link("/cat/" + c[0] + "/")}" class="{"on" if path == "/cat/" + c[0] + "/" else ""}">{c[1]}</a>' for c in CATS)
    return f"""<!DOCTYPE html>
<html lang="mn"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{full}</title><meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(canon)}"><link rel="alternate" type="application/rss+xml" title="{e(NAME)}" href="{link('/rss.xml')}">
<meta property="og:site_name" content="{e(NAME)}"><meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{e(canon)}"><meta property="og:type" content="{'article' if path.startswith('/a/') else 'website'}">{f'<meta property="og:image" content="{og_img}">' if og_img else ''}<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#070b1a">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%23070b1a'/%3E%3Ccircle cx='16' cy='16' r='7' fill='%23ff3b30'/%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Unbounded:wght@500;700;800&family=Golos+Text:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{link('/style.css')}">
{analytics()}</head><body class="{cls}">
<canvas id="gl" aria-hidden="true"></canvas><div class="bgfx"></div>
<header class="top"><div class="wrap topi"><a class="logo" href="{link('/')}"><i></i><span>{e(NAME)}</span></a><nav class="nav">{nav}</nav>{f'<a class="fbf" href="{FB}" target="_blank" rel="noopener" aria-label="Facebook-т дагах">f Дагах</a>' if FB else ''}</div></header>
<main>{body}</main>
<footer><div class="wrap"><div class="fbig">{e(NAME)}</div><div class="frow"><span>{e(TAG)}</span><span><a href="{link('/rss.xml')}">RSS</a> · <a href="{link('/privacy/')}">Нууцлал</a> · {f'<a href="{FB}" target="_blank" rel="noopener">Facebook</a> ·' if FB else ''} © {dt.datetime.now(UB).year} {e(NAME)}</span></div></div></footer>
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js" defer></script>
<script src="{link('/app.js')}" defer></script>
{"".join(sorted(EMBED_SCRIPTS))}</body></html>"""


def empty(msg):
    return f'<div class="wrap"><div class="empty"><h2>{msg}</h2></div></div>'


WX = ('<section class="wrap wxs rv" aria-label="Цаг агаар"><div class="sech"><h2>Цаг агаар</h2>'
      '<span class="msg" id="wxt">21 аймаг, нийслэл · шууд</span></div>'
      '<div class="wx" id="wx"><div class="wxbig" id="wxbig"><div class="wxsky" id="wxsky"></div>'
      '<div class="wxin"><p class="wxload">Цаг агаарыг ачаалж байна…</p></div></div>'
      '<div class="wxrail" id="wxrail"></div></div>'
      '<p class="wxsrc">Мэдээлэл: <a href="https://open-meteo.com/" rel="noopener">Open-Meteo</a></p></section>')


def home():
    word = "".join(f'<span style="animation-delay:{i*60}ms">{e(ch)}</span>' for i, ch in enumerate(NAME))
    hero = (f'<section class="wrap hero"><h1 aria-label="{e(NAME)}">{word}</h1><div class="hrow"><p>{e(TAG)}</p>'
            f'<span class="hint"><b></b>Гүйлгэж үзээрэй</span></div></section>')
    if not posts:
        return hero + WX + empty("Одоогоор нийтлэл алга")
    lead = next((p for p in posts[:12] if p.get("featured")), posts[0])
    rest = [p for p in posts if p is not lead]
    out = WX + (f'<div class="wrap"><a class="lead rv" href="{link("/a/" + lead["id"] + "/")}"><div class="art">{picture(lead)}</div>'
           f'<div class="tx">{kick(lead)}<h2>{e(lead["title"])}</h2><p class="dek">{e(lead.get("dek") or plain(lead.get("body")))}</p><span class="more">Унших</span></div></a>')
    if rest:
        out += ('<section class="sec rv"><div class="sech"><h2>Шинэ</h2><div class="ctl"><button data-rail="-1" aria-label="Өмнөх">←</button>'
                '<button data-rail="1" aria-label="Дараах">→</button></div></div><div class="rail" id="rail" tabindex="0">'
                + "".join(card(p) for p in rest[:12]) + "</div></section>")
    out += ad("home_top")
    for i, c in enumerate(CATS):
        if i == 3:
            out += ad("home_middle")
        xs = [p for p in rest if p["cat"] == c[0]][:3]
        if xs:
            out += (f'<section class="sec rv"><div class="sech"><h2 style="color:{c[2]}">{c[1]}</h2><a href="{link("/cat/" + c[0] + "/")}">Бүгдийг үзэх →</a></div>'
                    f'<div class="grid">{"".join(card(p) for p in xs)}</div></section>')
    return hero + out + "</div>"


TICKER = ('<div class="ticker"><div class="tradingview-widget-container"><div class="tradingview-widget-container__widget"></div>'
          '<script type="text/javascript" src="https://s3.tradingview.com/external-embedding/embed-widget-ticker-tape.js" async>'
          '{"symbols":[{"proName":"BITSTAMP:BTCUSD","title":"Bitcoin"},{"proName":"BITSTAMP:ETHUSD","title":"Ethereum"},'
          '{"proName":"FOREXCOM:SPXUSD","title":"S&P 500"},{"proName":"FOREXCOM:NSXUSD","title":"Nasdaq 100"},'
          '{"proName":"OANDA:XAUUSD","title":"Алт"},{"proName":"TVC:USOIL","title":"Нефть"},{"proName":"FX_IDC:USDMNT","title":"USD/MNT"}],'
          '"showSymbolLogo":true,"colorTheme":"dark","isTransparent":true,"displayMode":"adaptive","locale":"en"}</script></div></div>')
LIVE = ('<section class="sec live"><div class="sech"><h2>Шууд урсгал</h2><span class="msg">Дэлхийн зах зээлийн мэдээ секунд тутам (англиар)</span></div>'
        '<div class="tradingview-widget-container"><div class="tradingview-widget-container__widget"></div>'
        '<script type="text/javascript" src="https://s3.tradingview.com/external-embedding/embed-widget-timeline.js" async>'
        '{"feedMode":"all_symbols","isTransparent":true,"displayMode":"regular","width":"100%","height":560,"colorTheme":"dark","locale":"en"}</script></div></section>')
RISK = ('<p class="risk">Энэ мэдээ нь зөвхөн мэдээлэл бөгөөд хөрөнгө оруулалтын зөвлөгөө биш. Арилжаа, ялангуяа крипто ба хөшүүрэгтэй (leverage) арилжаа '
        'өндөр эрсдэлтэй бөгөөд хөрөнгөө бүхэлд нь алдах магадлалтай. Шийдвэр гаргахаасаа өмнө өөрөө судалж, мэргэжлийн зөвлөгөө аваарай.</p>')


def cat_page(c):
    xs = [p for p in posts if p["cat"] == c[0]]
    grid = f'<div class="grid">{"".join(card(p) for p in xs)}</div>' if xs else '<p class="empty">Энэ ангилалд нийтлэл алга.</p>'
    tk = TICKER if c[0] == "trading" else ""
    lv = LIVE if c[0] == "trading" else ""
    return (f'<div class="wrap" style="padding-top:48px">{tk}{lv}<section class="sec"><div class="sech"><h1 class="ch" style="color:{c[2]}">{c[1]}</h1>'
            f'<span class="msg">{len(xs)} нийтлэл</span></div>{grid}</section></div>')


def article(p):
    c = cat(p["cat"])
    more = [x for x in posts if x["cat"] == p["cat"] and x is not p][:3]
    upd = f'<span>Шинэчилсэн: {fmt_t(p["u"])}</span>' if p["u"] and p["u"] - p["d"] > dt.timedelta(minutes=1) else ""
    cap = f'<p class="cap">{inline(p["imageCredit"])}</p>' if p.get("image") and p.get("imageCredit") else ""
    dek = f'<p class="dek">{e(p["dek"])}</p>' if p.get("dek") else ""
    by = f'<span>Сурвалжлагч: <b>{e(p["byline"])}</b></span>' if p.get("byline") else ""
    rel = (f'<section class="sec"><div class="sech"><h2>Холбоотой</h2></div><div class="grid">{"".join(card(x) for x in more)}</div></section>') if more else ""
    tk = TICKER if p["cat"] == "trading" else ""
    return (f'<div class="wrap">{tk}<article class="story"><a class="back" href="{link("/cat/" + c[0] + "/")}">← {c[1]}</a><div class="sp">{kick(p)}'
            f'<h1>{e(p["title"])}</h1>{dek}'
            f'<div class="by">{by}<span>{fmt_t(p["d"])}</span>{upd}</div>{embed(p.get("embed")) or (f'<figure class="art">{picture(p)}</figure>' + cap)}'
            f'<div class="body">{markdown(p.get("body"))}</div>{RISK if p["cat"] == "trading" else ""}'
            f'{ad("article")}<div class="share"><button class="btn" data-copy="{e(URL + "/a/" + p["id"] + "/")}">Холбоос хуулах</button>'
            f'<a class="btn" href="https://www.facebook.com/sharer/sharer.php?u={e(URL + "/a/" + p["id"] + "/")}" target="_blank" rel="noopener">Facebook-д хуваалцах</a></div>{FOLLOW}'
            f'</div></article>{rel}</div>')


def write(path, text):
    f = OUT / path.lstrip("/")
    if path.endswith("/"):
        f = f / "index.html"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")


# ---------- build ----------
if OUT.exists():
    shutil.rmtree(OUT)
shutil.copytree(ROOT / "static", OUT)
(OUT / ".nojekyll").write_text("")
cname = ROOT / "CNAME"
if cname.exists():
    shutil.copy(cname, OUT / "CNAME")

EMBED_SCRIPTS.clear()
write("/", page(NAME, TAG, home(), "/", "home"))
for c in CATS:
    write(f"/cat/{c[0]}/", page(c[1], f"{c[1]} — {NAME}", cat_page(c), f"/cat/{c[0]}/", "home"))
for p in posts:
    EMBED_SCRIPTS.clear()
    body_html = article(p)
    img = p.get("image") or ""
    origin = URL[: -len(BASE)] if BASE and URL.endswith(BASE) else URL
    og = e(origin + BASE + img) if img.startswith("/") else (e(img) if img.startswith("https://") else "")
    write(f"/a/{p['id']}/", page(p["title"], p.get("dek") or plain(p.get("body")), body_html, f"/a/{p['id']}/", "read", og))
PRIVACY = """
<h1>Нууцлалын бодлого</h1>
<p>Swipe (swipe.mn) нь мэдээний вэб сайт юм. Бид уншигчдаас бүртгэл, нэр, утас, имэйл зэрэг хувийн мэдээлэл цуглуулдаггүй.</p>
<h2>Хандалтын статистик</h2>
<p>Сайтын хандалтыг ойлгохын тулд Google Tag Manager / Google Analytics ашигладаг. Эдгээр нь күүки ашиглан нэр нь үл мэдэгдэх статистик (хуудас үзэлт, төхөөрөмжийн төрөл, ойролцоо байршил) цуглуулна. Та хөтчийнхөө тохиргооноос күүкиг хааж болно.</p>
<h2>Гуравдагч талын агуулга</h2>
<p>Цаг агаарын мэдээг Open-Meteo, зах зээлийн мэдээг TradingView-ээс, зарим мэдээнд Instagram, X, YouTube, TikTok, Facebook-ийн нийтлэлийг шигтгэж харуулдаг. Эдгээр үйлчилгээ өөрийн нууцлалын бодлогын дагуу ажиллана.</p>
<h2>Facebook хуудас</h2>
<p>Swipe-ийн мэдээг Swipe.mn Facebook хуудсанд автоматаар нийтэлдэг. Энэ үйлчилгээ зөвхөн манай хуудсанд нийтлэл оруулах эрхтэй бөгөөд Facebook хэрэглэгчдийн хувийн мэдээллийг цуглуулж, хадгалдаггүй.</p>
<h2>Мэдээлэл устгуулах</h2>
<p>Бид хувийн мэдээлэл хадгалдаггүй тул устгах өгөгдөл байхгүй. Асуулт байвал Swipe.mn Facebook хуудсаар мессеж бичиж холбогдоно уу.</p>
<p><small>Шинэчилсэн: 2026-12-21</small></p>
"""
write("/privacy/", page("Нууцлалын бодлого", "Swipe-ийн нууцлалын бодлого", f'<div class="wrap"><article class="story"><div class="body">{PRIVACY}</div></article></div>', "/privacy/", "read"))
write("/404.html", page("Хуудас олдсонгүй", TAG, empty(f'Хуудас олдсонгүй<br><a class="btn pri" href="{link("/")}">Нүүр хуудас</a>'), "/404.html", "read"))

items = "".join(
    f"<item><title>{e(p['title'])}</title><link>{e(URL)}/a/{p['id']}/</link><guid>{e(URL)}/a/{p['id']}/</guid>"
    f"<pubDate>{p['d'].strftime('%a, %d %b %Y %H:%M:%S %z')}</pubDate><category>{e(cat(p['cat'])[1])}</category>"
    f"<description>{e(p.get('dek') or plain(p.get('body')))}</description></item>" for p in posts[:50])
write("/rss.xml", f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{e(NAME)}</title><link>{e(URL)}/</link>'
                  f'<description>{e(TAG)}</description><language>mn</language>{items}</channel></rss>')
urls = [URL + "/"] + [f"{URL}/cat/{c[0]}/" for c in CATS] + [f"{URL}/a/{p['id']}/" for p in posts]
write("/sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                      + "".join(f"<url><loc>{e(u)}</loc></url>" for u in urls) + "</urlset>")
write("/robots.txt", f"User-agent: *\nAllow: /\nDisallow: /admin/\nSitemap: {URL}/sitemap.xml\n")
print(f"built {len(posts)} posts into {OUT}")
