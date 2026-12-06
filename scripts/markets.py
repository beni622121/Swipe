#!/usr/bin/env python3
"""Hourly trading news for Swipe, written in Mongolian by Gemini (free tier).

Reads public RSS feeds of market news, picks up to MAX_POSTS fresh items that
were not covered yet, asks Gemini to write a short original Mongolian article
from each item's headline and summary, and saves them to content/posts/.
Standard library only. Needs the GEMINI_API_KEY environment variable.
"""
import datetime as dt, email.utils, html, json, os, pathlib, re, sys, urllib.request
import urllib.error
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
POSTS = ROOT / "content/posts"
STATE = ROOT / "content/state/markets_seen.json"
UB = dt.timezone(dt.timedelta(hours=8))
MAX_POSTS = int(os.environ.get("MAX_POSTS", "2"))
WINDOW_H = float(os.environ.get("WINDOW_HOURS") or "6")
KEY = os.environ.get("GEMINI_API_KEY", "").strip()
API = "https://generativelanguage.googleapis.com/v1beta"

FEEDS = [
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
    ("Cointelegraph", "https://cointelegraph.com/rss"),
    ("CNBC", "https://www.cnbc.com/id/10000664/device/rss/rss.html"),
    ("CNBC", "https://www.cnbc.com/id/20910258/device/rss/rss.html"),
    ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    ("Decrypt", "https://decrypt.co/feed"),
    ("Investing.com", "https://www.investing.com/rss/news_25.rss"),
]
KEYWORDS = ["bitcoin", "btc", "ether", "crypto", "stablecoin", "etf", "fed", "rate", "inflation", "cpi", "jobs",
            "s&p", "nasdaq", "dow", "stocks", "shares", "earnings", "gold", "oil", "dollar", "yuan", "treasury",
            "yield", "mongolia", "sec", "binance", "coinbase", "nvidia", "apple", "tesla", "market"]


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def get(url, data=None, headers=None, timeout=30):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "SwipeNewsBot/1.0 (+https://swipe.mn)", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def clean(t, n=900):
    t = html.unescape(re.sub(r"<[^>]+>", " ", t or ""))
    t = re.sub(r"\s+", " ", t).strip()
    return t[:n]


def parse_date(s):
    if not s:
        return None
    try:
        d = email.utils.parsedate_to_datetime(s)
    except Exception:
        try:
            d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def read_feeds():
    items = []
    for name, url in FEEDS:
        try:
            root = ET.fromstring(get(url))
        except Exception as ex:
            log(f"feed failed {name}: {ex}")
            continue
        for it in root.iter("item"):
            g = lambda tag: (it.findtext(tag) or "").strip()
            link = g("link") or g("guid")
            d = parse_date(g("pubDate") or g("{http://purl.org/dc/elements/1.1/}date"))
            if not link or not d:
                continue
            items.append({"source": name, "title": clean(g("title"), 300), "summary": clean(g("description")),
                          "link": link, "date": d})
    return items


def score(it):
    t = (it["title"] + " " + it["summary"]).lower()
    return sum(1 for k in KEYWORDS if k in t)


def models():
    """Pick a current Flash model from the API (model names change often)."""
    try:
        data = json.loads(get(f"{API}/models?pageSize=200", headers={"x-goog-api-key": KEY}))
    except Exception as ex:
        log("list models failed:", ex)
        return ["gemini-flash-latest"]
    names = [m["name"].split("/", 1)[1] for m in data.get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    bad = ("image", "tts", "audio", "live", "embedding", "omni")
    lite = sorted([n for n in names if "flash-lite" in n and not any(b in n for b in bad)], reverse=True)
    flash = sorted([n for n in names if "flash" in n and "lite" not in n and "preview" not in n and not any(b in n for b in bad)], reverse=True)
    first = [n for n in ("gemini-flash-lite-latest", "gemini-flash-latest") if n in names]
    out = []
    for n in first + lite + flash:
        if n not in out:
            out.append(n)
    return out or ["gemini-flash-latest"]


PROMPT = """Чи Монгол хэл дээрх "Swipe" мэдээний сайтын зах зээлийн сэтгүүлч. Доорх англи мэдээний гарчиг, хураангуйг үндэслэн залуу арилжаачдад зориулсан БОГИНО, ӨӨРИЙН ҮГЭЭР бичсэн монгол мэдээ бич.

Дүрэм:
- Зөвхөн доор өгөгдсөн баримтыг ашигла. Шинэ тоо, үнэ, нэр, ишлэл, огноо ЗОХИОЖ БОЛОХГҮЙ. Мэдээлэл дутуу бол товч бич.
- Эх бичвэрийг өгүүлбэр өгүүлбэрээр нь орчуулж болохгүй; утгыг нь өөрийн үгээр, монгол уншигчид ойлгомжтой бич.
- Худалдах/авах/хадгалах зөвлөгөө, өөрийн үнийн таамаг, "одоо авах цаг" маягийн хийрхэл бүү бич. Шинжээчийн таамгийг зөвхөн нэрээр нь иш татан бичнэ.
- Мэргэжлийн үгийг товч тайлбарла (жишээ нь "ETF буюу биржээр арилжаалагддаг сан").
- Цаг: эх мэдээ {when} (Улаанбаатарын цагаар) нийтлэгдсэн. Үнэ, хувь дурдвал "эх сурвалжийн мэдээлснээр" гэж тодорхой бич.
- body: 120–260 үг, догол мөрүүдийг хоосон мөрөөр тусгаарла, "## " дэд гарчиг 0–1. HTML, холбоос бүү оруул. Төгсгөлд "Эх сурвалж: {source}" гэж бич.
- coverText: мэдээний гол баримтаас 6 хүртэл тэмдэгттэй богино бичиг (жишээ "$BTC", "-3.2%", "ФЕД", "S&P", "АЛТ"). coverKicker: 2–4 үг (жишээ "Крипто зах зээл", "АНУ-ын хувьцаа").
- Хэрэв мэдээ зах зээл, санхүү, эдийн засагт хамааралгүй бол skip=true гэж буцаа.

Эх мэдээ ({source}):
Гарчиг: {title}
Хураангуй: {summary}

Сүүлийн үед Swipe дээр гарсан арилжааны гарчгууд (давхардуулж болохгүй):
{recent}
"""

DEAD = set()

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "skip": {"type": "BOOLEAN"},
        "title": {"type": "STRING"},
        "dek": {"type": "STRING"},
        "coverText": {"type": "STRING"},
        "coverKicker": {"type": "STRING"},
        "body": {"type": "STRING"},
    },
    "required": ["skip", "title", "dek", "coverText", "coverKicker", "body"],
}


def write_article(it, recent, model_list):
    when = it["date"].astimezone(UB).strftime("%Y-%m-%d %H:%M")
    prompt = PROMPT.format(when=when, source=it["source"], title=it["title"], summary=it["summary"] or "(хураангуй алга)",
                           recent="\n".join("- " + t for t in recent[:20]) or "- (алга)")
    def payload(think):
        gc = {"temperature": 0.4, "responseMimeType": "application/json", "responseSchema": SCHEMA}
        if think:
            gc["thinkingConfig"] = {"thinkingBudget": 0}
        return json.dumps({"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": gc}).encode()
    for m in [x for x in model_list if x not in DEAD][:3]:
      for think in ((False,) if "lite" in m else (True, False)):
        try:
            res = json.loads(get(f"{API}/models/{m}:generateContent", data=payload(think),
                                 headers={"Content-Type": "application/json", "x-goog-api-key": KEY}, timeout=120))
            text = res["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text), m
        except urllib.error.HTTPError as ex:
            log(f"model {m} HTTP {ex.code}: {ex.read()[:200]!r}")
            if ex.code == 400 and think:
                continue  # retry without thinkingConfig
            if ex.code in (429, 404, 403):
                DEAD.add(m)
            break
        except Exception as ex:
            log(f"model {m} failed: {str(ex)[:200]}")
            break
    return None, None


def valid(a):
    if not a or a.get("skip"):
        return False
    cyr = lambda s: len(re.findall(r"[А-Яа-яӨөҮүЁё]", s or ""))
    if cyr(a.get("title")) < 10 or cyr(a.get("body")) < 300:
        return False
    if re.search(r"<|https?://", a.get("body", "")):
        return False
    return True


def main():
    if not KEY:
        log("GEMINI_API_KEY is not set; nothing to do.")
        return 0
    STATE.parent.mkdir(parents=True, exist_ok=True)
    seen = set(json.loads(STATE.read_text())) if STATE.exists() else set()
    now = dt.datetime.now(dt.timezone.utc)
    recent = []
    for f in sorted(POSTS.glob("*.json"), reverse=True):
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if p.get("cat") == "trading":
            recent.append(p.get("title", ""))
    items = [i for i in read_feeds() if i["link"] not in seen and now - i["date"] <= dt.timedelta(hours=WINDOW_H)
             and i["date"] <= now + dt.timedelta(minutes=5) and score(i) > 0]
    uniq = {}
    for i in items:
        k = re.sub(r"\W+", "", i["title"].lower())[:60]
        uniq.setdefault(k, i)
    items = sorted(uniq.values(), key=lambda i: (score(i), i["date"]), reverse=True)
    log(f"{len(items)} fresh candidate items")
    if not items:
        return 0
    model_list = models()
    log("models:", model_list[:3])
    made, fails, tries = 0, 0, 0
    stamp = dt.datetime.now(UB)
    for it in items:
        if made >= MAX_POSTS:
            break
        if fails >= 3 or tries >= 6:
            log("stopping: too many failures or attempts")
            break
        tries += 1
        seen.add(it["link"])
        art, model = write_article(it, recent, model_list)
        if art is None:
            fails += 1
            seen.discard(it["link"])
            continue
        if not valid(art):
            log("skipped:", it["title"][:80])
            continue
        made += 1
        body = art["body"].strip()
        if "Эх сурвалж" not in body:
            body += f"\n\nЭх сурвалж: {it['source']}"
        d = (stamp - dt.timedelta(minutes=made)).replace(microsecond=0)
        out = {
            "title": art["title"].strip()[:140], "dek": art["dek"].strip()[:260], "cat": "trading",
            "date": d.isoformat(), "byline": "Swipe редакц",
            "coverText": art["coverText"].strip()[:8], "coverKicker": art["coverKicker"].strip()[:40],
            "embed": "", "image": "", "imageAlt": "", "imageCredit": "",
            "featured": False, "draft": False, "body": body,
        }
        name = POSTS / f"gem{stamp:%Y%m%d-%H%M}-{made}.json"
        name.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        recent.insert(0, out["title"])
        log(f"wrote {name.name} with {model}: {out['title']}")
    STATE.write_text(json.dumps(sorted(seen)[-800:], indent=0) + "\n")
    print(made)
    return 0


if __name__ == "__main__":
    sys.exit(main())
