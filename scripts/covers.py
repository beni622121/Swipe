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
AI_V = 3
HOURS = float(os.environ.get("COVER_HOURS") or "336")
UB = dt.timezone(dt.timedelta(hours=8))

STYLE = {
    "politics": "deep navy and electric blue palette, parliament hall interiors, documents, microphones, winter city",
    "youth": "neon magenta and cyan palette, esports arena lights, stage lights, energetic",
    "trading": "dark green and lime palette, glowing candlestick charts, coins, trading screens",
    "economy": "teal and emerald palette, city skyline, abstract growth shapes",
    "society": "warm orange and amber palette, everyday life, Mongolian steppe and city",
    "sport": "red and white palette, stadium floodlights, motion blur",
    "tech": "violet and indigo palette, circuits, devices, holographic light",
    "culture": "golden ochre palette, traditional Mongolian patterns, felt, ger, heritage",
}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def http(url, data=None, headers=None, timeout=120):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "SwipeNewsBot/1.0 (+https://swipe.mn)", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


SCENE_SYS = (
    "You are the art director of a news site in Mongolia. Read the news item (usually in Mongolian) and describe ONE "
    "concrete, literal visual scene for its cover image, in English, 45-70 words. Show the actual subject: e.g. fuel price "
    "-> close-up of a fuel pump nozzle and a petrol station at dusk; extreme cold -> frozen river valley, frost, steaming "
    "breath of horses; trade figures -> container trains and trucks at a border terminal; stock futures -> trading screens. "
    "Setting: if the story is in Mongolia, use authentic Mongolian settings (Ulaanbaatar's modern glass towers, Soviet-era "
    "apartment blocks, ger districts on hillsides, snowy steppe, Gobi desert, wooden fences, Land Cruisers, horses). "
    "NEVER use onion domes, mosques, minarets, palaces or fantasy castles. Never mention brand or company names, logos, stamps or words. Vary the composition; avoid generic office trading screens unless the story is purely about markets. No text, signs, logos, flags, faces or real "
    "people; people only as small anonymous figures from behind. For tragedies or crime, be calm and symbolic. "
    "Reply with the scene description only."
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
    scene = re.sub(r"(?i)\bulaanbaatar\b", "a Mongolian city of Soviet-era apartment blocks and modern glass towers", scene)
    scene = re.sub(r"[^.]*\b(logo|logos|stamp|sign|banner|headline)\b[^.]*\.", "", scene, flags=re.I)
    return re.sub(r"\s{2,}", " ", scene).strip()


def prompt_for(p):
    style = STYLE.get(p.get("cat"), STYLE["society"])
    scene = scene_for(p)
    if scene:
        log("scene:", scene[:160])
    else:
        scene = f"A symbolic scene about: {p.get('dek') or p.get('title','')}"
    return (
        f"{scene} "
        "Style: premium editorial cover illustration, cinematic semi-realistic 3D render, dramatic volumetric light, "
        f"shallow depth of field, rich detail, magazine quality, color mood: {style}. Wide 16:9 composition. "
        "No text, no letters, no numbers, no logos, no watermarks, no faces, no onion domes, no palaces."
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


def cloudflare(prompt, seed):
    """Cloudflare Workers AI, FLUX.1 schnell: free 10,000 neurons/day (~150+ images)."""
    if not (CF_ID and CF_TOKEN):
        return None, None
    url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    body = json.dumps({"prompt": prompt[:2000], "steps": 6}).encode()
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
        if img and not (img.startswith("/uploads/ai/") and p.get("aiV", 1) < AI_V):
            continue
        try:
            d = dt.datetime.fromisoformat(str(p.get("date", "")).replace("Z", "+00:00"))
        except Exception:
            continue
        if d.tzinfo is None:
            d = d.replace(tzinfo=UB)
        if now - d > dt.timedelta(hours=HOURS):
            continue
        todo.append((d, f, p))
    todo.sort(key=lambda x: x[0], reverse=True)
    log(f"{len(todo)} posts need a cover")
    models = gemini_models() if KEY else []
    log("image models:", models[:4])
    made, fails = 0, 0
    for _, f, p in todo[:MAX]:
        pr = prompt_for(p)
        seed = int(re.sub(r"\D", "", f.stem)[-9:] or 1)
        raw, src = cloudflare(pr, seed)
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
        (OUT / f"{f.stem}.jpg").write_bytes(jpg)
        p["image"] = f"/uploads/ai/{f.stem}.jpg"
        p["imageAlt"] = "Мэдээний сэдвийг илэрхийлсэн AI чимэглэл"
        p["imageCredit"] = "Чимэглэл: AI-аар бүтээв (бодит зураг биш)"
        p["aiV"] = AI_V
        f.write_text(json.dumps(p, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        made += 1
        log(f"cover {f.stem} via {src} ({len(jpg)//1024} KB)")
        time.sleep(2)
    print(made)


if __name__ == "__main__":
    main()
