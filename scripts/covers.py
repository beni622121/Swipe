#!/usr/bin/env python3
"""Make an AI illustration for each new Swipe article that has no picture yet.

Uses a Gemini image model (GEMINI_API_KEY) Cloudflare Workers AI (FLUX.1 schnell, free daily quota) first, then Gemini
image models if the account has quota. Images are clearly credited on the site as AI illustrations,
never presented as real photos, and never show real, identifiable people.
Saves JPEGs to static/uploads/ai/<post id>.jpg and fills image, imageAlt and
imageCredit in the post. Needs Pillow for JPEG conversion.
"""
import base64, datetime as dt, io, json, os, pathlib, re, sys, time, urllib.error, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
POSTS = ROOT / "content/posts"
OUT = ROOT / "static/uploads/ai"
KEY = os.environ.get("GEMINI_API_KEY", "").strip()
API = "https://generativelanguage.googleapis.com/v1beta"
MAX = int(os.environ.get("MAX_COVERS") or "6")
AI_V = 5
REDO_HOURS = float(os.environ.get("REDO_HOURS") or "30")
POOL = OUT / "pool"
POOL_SIZE = 8
TOPICS = [  # trading stories reuse a pool of images per topic, so the free daily quota goes to real news
    ("crypto", r"биткойн|bitcoin|btc|крипто|crypto|этер|ether|eth|solana|stablecoin|токен", "a glowing physical gold coin with circuit patterns resting on dark stone, blockchain light trails, night"),
    ("oil", r"нефть|газрын тос|oil|brent|wti|opec|бензин|шатахуун", "oil tanker at sea and refinery towers at dusk, orange flare light"),
    ("gold", r"алт|gold|мөнгө металл|silver|зэс|copper", "stacked gold bars in a dim vault, warm light, shallow depth of field"),
    ("fx", r"доллар|юань|евро|рубль|ханш|валют|forex|usd|dollar|yen|иен|төгрөг", "banknotes of many currencies fanned on a dark desk, soft spotlight"),
    ("rates", r"фрс|fed|хүү|rate|инфляц|inflation|төв банк|central bank|бонд|bond|treasury", "monumental central bank columns at dawn, long shadows, empty stone steps"),
    ("stocks", r"хувьцаа|stock|s&p|nasdaq|dow|фьючерс|futures|индекс|index|nvidia|apple|tesla", "a wall of abstract glowing green and red market charts without numbers in a dark trading floor, silhouettes"),
    ("markets", r".", "aerial view of a glowing financial district at night, light trails"),
]
HOURS = float(os.environ.get("COVER_HOURS") or "336")
UB = dt.timezone(dt.timedelta(hours=8))

STYLE = {
    "politics": "deep navy and cool blue accents",
    "youth": "neon magenta and cyan accents",
    "trading": "dark green and lime accents",
    "economy": "teal and emerald accents",
    "society": "warm amber accents",
    "sport": "red accents, motion",
    "tech": "violet and indigo accents",
    "culture": "golden ochre accents",
}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def http(url, data=None, headers=None, timeout=120):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "SwipeNewsBot/1.0 (+https://swipe.mn)", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


SCENE_SYS = (
    "You are the photo editor of a Mongolian news site. Read the news item (usually in Mongolian) and write ONE concrete, "
    "literal scene for its cover image, in English, 50-75 words. First decide WHERE the story happens and depict that "
    "place accurately: Red Sea -> arid desert coastline, cargo ships, hazy sun; Bangladesh -> dense humid South Asian city "
    "streets; Europe -> European city; USA -> American city. Show the actual subject of the story (the object, place or "
    "situation), not a generic symbol. Mongolian settings must be authentic: Ulaanbaatar = Soviet-era apartment blocks, "
    "modern glass towers, wide avenues, winter smog, Bogd Khan mountain; ger district = white round felt gers and small "
    "wooden houses behind wooden fences on hillsides with chimney smoke; countryside = vast steppe, Gobi desert, horses, "
    "livestock, Land Cruisers. Specify camera and light (e.g. 'wide-angle, golden hour', 'aerial drone view, blue hour', "
    "'close-up, shallow depth of field'). NEVER onion domes, mosques, minarets, palaces or fantasy castles. Never mention "
    "brand or company names, logos, stamps, screens with text or any words. No faces or real people; people only as small "
    "anonymous figures seen from behind. For tragedies, crime or conflict be calm and respectful (aftermath, empty street, "
    "candles), never gore. Reply with the scene description only."
)


def cf_text(messages):
    if not (CF_ID and CF_TOKEN):
        return ""
    for model in ("@cf/meta/llama-3.3-70b-instruct-fp8-fast", "@cf/meta/llama-3.1-8b-instruct"):
        url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ID}/ai/run/{model}"
        try:
            res = json.loads(http(url, data=json.dumps({"messages": messages, "max_tokens": 200}).encode(),
                                  headers={"Authorization": f"Bearer {CF_TOKEN}", "Content-Type": "application/json"}, timeout=60))
            out = (res.get("result") or {}).get("response")
            if isinstance(out, dict):
                out = json.dumps(out)
            if out and len(out.strip()) > 30:
                return out.strip().strip('"')
        except urllib.error.HTTPError as ex:
            log(f"{model} HTTP {ex.code}: {ex.read()[:160]!r}")
        except Exception as ex:
            log(f"{model} failed: {str(ex)[:160]}")
    return ""


def scene_for(p):
    body = re.sub(r"\s+", " ", str(p.get("body", "")))[:900]
    user = f"Category: {p.get('cat','')}\nTitle: {p.get('title','')}\nSummary: {p.get('dek','')}\nText: {body}"
    scene = cf_text([{"role": "system", "content": SCENE_SYS}, {"role": "user", "content": user}])
    if not scene:
        return ""
    # strip brand / company names (Latin words that appear in the article) so FLUX doesn't paint logos
    src = f"{p.get('title','')} {p.get('dek','')} {body}"
    for w in set(re.findall(r"[A-Za-z][A-Za-z0-9.&'-]{2,}", src)):
        if w.lower() in ("the", "and", "for", "ceo", "usd", "etf"):
            continue
        scene = re.sub(rf"(?i)\b{re.escape(w)}('s)?\b", "", scene)
    scene = re.sub(r"(?i)\b(state great khural|parliament(ary)?( building| hall| chamber)?|legislat\w+ (hall|chamber))\b", "a grand modern civic building", scene)
    scene = re.sub(r"(?i)\bulaanbaatar\b", "a Mongolian city of Soviet-era apartment blocks and modern glass towers", scene)
    scene = re.sub(r"[,;]?[^,.;]*\b(logo|logos|stamp|signs?|banners?|headlines?)\b[^,.;]*", "", scene, flags=re.I)
    return re.sub(r"\s{2,}", " ", scene).strip()


FALLBACK = {  # used only when the scene writer fails; never feed Mongolian text to the image model
    "politics": "wide-angle view of a government building on a cold clear winter morning in Ulaanbaatar, long shadows, empty plaza",
    "economy": "container trains and trucks at a busy border terminal on the steppe, golden hour, aerial view",
    "society": "Ulaanbaatar street at blue hour, Soviet-era apartment blocks and modern towers, small figures walking from behind",
    "sport": "empty sports arena with dramatic floodlights and haze, wide-angle",
    "tech": "close-up of a glowing circuit board and fiber optic light, shallow depth of field",
    "culture": "white felt ger on a snowy steppe at sunset, smoke from the chimney, horses nearby",
    "youth": "esports arena stage with neon magenta and cyan lights, crowd silhouettes from behind",
    "trading": "aerial view of a glowing financial district at night, light trails",
}
BAD = r"(?i)\b(onion[- ]domes?|domes?|domed|cathedral|church|kremlin|palace|castle|mosque|minaret|flags?|banners?|text|words?|letters?|numbers?|logos?)\b"


def clean_scene(scene):
    scene = re.sub(r"[\u0400-\u04FF]+", "", scene)        # no Cyrillic for the image model
    scene = re.sub(r"\b\d[\d,.%]*\b", "", scene)           # no numbers (they become painted text)
    scene = re.sub(r"[,;]?\s*\b(no|without|never|avoid)\b[^,.;]*", "", scene, flags=re.I)  # negatives prime the model
    scene = re.sub(BAD, "", scene)
    return re.sub(r"\s{2,}", " ", scene).strip()


def prompt_for(p):
    style = STYLE.get(p.get("cat"), STYLE["society"])
    scene = clean_scene(scene_for(p) or "")
    if len(scene) < 40:
        log("scene writer failed; using category fallback")
        scene = FALLBACK.get(p.get("cat"), FALLBACK["society"])
    log("scene:", scene[:200])
    return (
        f"{scene}. "
        "Award-winning cinematic editorial photograph, photorealistic, natural colors, dramatic but realistic light, "
        f"sharp focus, rich texture, subtle {style}. Wide 16:9 composition, clean image."
    )


def gemini_models():
    try:
        data = json.loads(http(f"{API}/models?pageSize=200", headers={"x-goog-api-key": KEY}, timeout=30))
    except Exception as ex:
        log("list models failed:", ex)
        return []
    names = [m["name"].split("/", 1)[1] for m in data.get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", []) and "image" in m["name"]
             and "tts" not in m["name"]]
    names.sort(key=lambda n: ("preview" in n, n), reverse=False)
    return names


DEAD = set()


def gemini_image(prompt, models):
    for m in [x for x in models if x not in DEAD][:3]:
        body = json.dumps({"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                           "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]}}).encode()
        try:
            res = json.loads(http(f"{API}/models/{m}:generateContent", data=body,
                                  headers={"Content-Type": "application/json", "x-goog-api-key": KEY}))
            for part in res["candidates"][0]["content"]["parts"]:
                d = part.get("inlineData") or part.get("inline_data")
                if d and d.get("data"):
                    return base64.b64decode(d["data"]), m
            log(f"{m}: no image in response")
        except urllib.error.HTTPError as ex:
            log(f"{m} HTTP {ex.code}: {ex.read()[:160]!r}")
            if ex.code in (400, 403, 404, 429):
                DEAD.add(m)
        except Exception as ex:
            log(f"{m} failed: {str(ex)[:160]}")
    return None, None


CF_ID = os.environ.get("CF_ACCOUNT_ID", "").strip()
CF_TOKEN = os.environ.get("CF_API_TOKEN", "").strip()
_m = re.search(r"(cfut_[A-Za-z0-9_\-]+|[A-Za-z0-9_\-]{40,})", CF_TOKEN)
if _m:  # tolerate a pasted curl line / "Bearer ..." / quotes
    CF_TOKEN = _m.group(1)


STEPS = 6


def cloudflare(prompt, seed):
    """Cloudflare Workers AI, FLUX.1 schnell: free 10,000 neurons/day (~150+ images)."""
    if not (CF_ID and CF_TOKEN):
        return None, None
    url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    body = json.dumps({"prompt": prompt[:2000], "steps": STEPS}).encode()
    try:
        res = json.loads(http(url, data=body, headers={"Authorization": f"Bearer {CF_TOKEN}", "Content-Type": "application/json"}))
        img = (res.get("result") or {}).get("image")
        if img:
            return base64.b64decode(img), "cloudflare-flux-schnell"
        log("cloudflare: no image", str(res)[:200])
    except urllib.error.HTTPError as ex:
        log(f"cloudflare HTTP {ex.code}: {ex.read()[:200]!r}")
    except Exception as ex:
        log("cloudflare failed:", str(ex)[:160])
    return None, None


def pollinations(prompt, seed):
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt[:900])
           + f"?width=1280&height=720&nologo=true&seed={seed}&model=flux")
    try:
        data = http(url, timeout=180)
        if len(data) > 20000:
            return data, "pollinations-flux"
    except Exception as ex:
        log("pollinations failed:", str(ex)[:160])
    return None, None


FLAG_PNG = ROOT / "static/brand/mn_flag.png"
FLAG_SRC = "https://upload.wikimedia.org/wikipedia/commons/4/4c/Flag_of_Mongolia.svg"  # MNS 6262:2011, public domain
MN_STATE = re.compile(r"УИХ|Улсын Их Хурал|Засгийн газар|Ерөнхийлөгч|Ерөнхий сайд|Монгол Улс|сайд|чуулган|Үндсэн хууль|"
                      r"төрийн|Төрийн|Их Хурал|УИХ-ын|намрын|хаврын", re.I)


def mn_flag():
    """The real Mongolian state flag, rendered from the official-spec SVG once and cached in the repo."""
    if FLAG_PNG.exists():
        from PIL import Image
        return Image.open(FLAG_PNG).convert("RGBA")
    try:
        import cairosvg
        from PIL import Image
        svg = http(FLAG_SRC, timeout=30)
        if b"<svg" not in svg[:600]:
            return None
        png = cairosvg.svg2png(bytestring=svg, output_width=480, output_height=240)
        FLAG_PNG.parent.mkdir(parents=True, exist_ok=True)
        FLAG_PNG.write_bytes(png)
        log("mongolian flag cached")
        return Image.open(io.BytesIO(png)).convert("RGBA")
    except Exception as ex:
        log("flag unavailable:", str(ex)[:160])
        return None


def add_flag(jpg):
    """Put the accurate Mongolian flag as a clean badge in the top-left corner (AI never draws flags)."""
    from PIL import Image, ImageFilter
    fl = mn_flag()
    if fl is None:
        return jpg
    im = Image.open(io.BytesIO(jpg)).convert("RGBA")
    w = 150
    fl = fl.resize((w, w // 2), Image.LANCZOS)
    x, y = 32, 28
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    box = Image.new("RGBA", (w + 6, w // 2 + 6), (0, 0, 0, 140))
    sh.paste(box, (x - 1, y + 3))
    sh = sh.filter(ImageFilter.GaussianBlur(6))
    im = Image.alpha_composite(im, sh)
    frame = Image.new("RGBA", (w + 4, w // 2 + 4), (255, 255, 255, 235))
    im.paste(frame, (x - 2, y - 2), frame)
    im.paste(fl, (x, y), fl)
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", quality=84, optimize=True, progressive=True)
    return buf.getvalue()


def has_symbols(raw):
    """Ask a small vision model whether the picture shows a flag, emblem or readable text. True = reject."""
    if not (CF_ID and CF_TOKEN):
        return False
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        im.thumbnail((512, 512))
        b = io.BytesIO(); im.save(b, "JPEG", quality=80)
        body = json.dumps({"image": list(b.getvalue()), "max_tokens": 8,
                           "prompt": "Does this picture show any national flag, coat of arms, state emblem or emblem "
                                     "on a wall? Answer only yes or no."}).encode()
        url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ID}/ai/run/@cf/llava-hf/llava-1.5-7b-hf"
        res = json.loads(http(url, data=body, headers={"Authorization": f"Bearer {CF_TOKEN}", "Content-Type": "application/json"}, timeout=60))
        ans = str((res.get("result") or {}).get("description") or (res.get("result") or {}).get("response") or "").lower()
        log("vision check:", ans[:40])
        return ans.strip().startswith("yes")
    except Exception as ex:
        log("vision check failed:", str(ex)[:120])
        return False


def to_jpeg(raw):
    from PIL import Image
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    w, h = im.size
    tw, th = 1280, 720
    scale = max(tw / w, th / h)
    im = im.resize((max(tw, int(w * scale + .5)), max(th, int(h * scale + .5))), Image.LANCZOS)
    w, h = im.size
    im = im.crop(((w - tw) // 2, (h - th) // 2, (w - tw) // 2 + tw, (h - th) // 2 + th))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82, optimize=True, progressive=True)
    return buf.getvalue()


def set_image(f, p, path):
    p["image"] = path
    p["imageAlt"] = "Мэдээний сэдвийг илэрхийлсэн AI чимэглэл"
    p["imageCredit"] = "Чимэглэл: AI-аар бүтээв (бодит зураг биш)"
    p["aiV"] = AI_V
    f.write_text(json.dumps(p, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(UB)
    todo = []
    for f in sorted(POSTS.glob("*.json"), reverse=True):
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if p.get("draft") or p.get("noAiImage"):
            continue
        img = str(p.get("image") or "")
        redo = img.startswith("/uploads/ai/") and p.get("aiV", 1) < AI_V
        if img and not redo:
            continue
        try:
            d = dt.datetime.fromisoformat(str(p.get("date", "")).replace("Z", "+00:00"))
        except Exception:
            continue
        if d.tzinfo is None:
            d = d.replace(tzinfo=UB)
        if now - d > dt.timedelta(hours=REDO_HOURS if img else HOURS):
            continue
        todo.append((d, f, p))
    # real news first (newest first), trading after; trading mostly reuses the pool
    todo.sort(key=lambda x: (x[2].get("cat") == "trading", -x[0].timestamp()))
    log(f"{len(todo)} posts need a cover")
    models = gemini_models() if KEY else []
    log("image models:", models[:4])
    made, fails = 0, 0
    global STEPS
    POOL.mkdir(parents=True, exist_ok=True)
    for _, f, p in todo[:MAX]:
        seed = int(re.sub(r"\D", "", f.stem)[-9:] or 1)
        if p.get("cat") == "trading":
            text = f"{p.get('title','')} {p.get('dek','')}".lower()
            key, _, scene = next(t for t in TOPICS if re.search(t[1], text))
            have = sorted(POOL.glob(f"{key}-*.jpg"))
            if len(have) >= POOL_SIZE:
                pick = have[seed % len(have)]
                set_image(f, p, "/uploads/ai/pool/" + pick.name)
                made += 1
                log(f"cover {f.stem} reused pool {pick.name}")
                continue
            pr = (f"{scene}. Style: award-winning cinematic editorial image, photorealistic, dramatic realistic light, "
                  "sharp focus, dark green and lime accents. Wide 16:9. No text, no numbers, no logos, no faces.")
            STEPS = 6
            raw, src = cloudflare(pr, seed)
            if raw:
                try:
                    jpg = to_jpeg(raw)
                except Exception:
                    continue
                name = f"{key}-{len(have)+1:02d}.jpg"
                (POOL / name).write_bytes(jpg)
                set_image(f, p, "/uploads/ai/pool/" + name)
                made += 1
                log(f"cover {f.stem} new pool image {name} via {src}")
                time.sleep(2)
                continue
        pr = prompt_for(p)
        STEPS = 8 if f.stem.startswith("auto") else 6
        raw, src = cloudflare(pr, seed)
        if raw and has_symbols(raw):  # AI-drawn flags/emblems are always wrong: redraw once
            log("flag/emblem detected, redrawing")
            raw2, src2 = cloudflare(pr + " Plain unmarked walls and empty flagpoles.", seed + 7)
            if raw2 and not has_symbols(raw2):
                raw, src = raw2, src2
        if not raw and models:
            raw, src = gemini_image(pr, models)
        if not raw:
            fails += 1
            if fails >= 2:
                log("no image service available right now; will retry next hour")
                break
            continue
        try:
            jpg = to_jpeg(raw)
        except Exception as ex:
            log("image decode failed:", ex)
            continue
        if MN_STATE.search(f"{p.get('title','')} {p.get('dek','')}") and p.get("cat") in ("politics", "economy", "society"):
            jpg = add_flag(jpg)
        (OUT / f"{f.stem}.jpg").write_bytes(jpg)
        set_image(f, p, f"/uploads/ai/{f.stem}.jpg")
        made += 1
        log(f"cover {f.stem} via {src} ({len(jpg)//1024} KB)")
        time.sleep(2)
    print(made)


if __name__ == "__main__":
    main()
