"""Post today's Swipe stories to the Facebook Page, one per run, spread through the day.

Each run posts the next not-yet-posted morning story (auto<YYYYMMDD>-NN) of today as a link post.
Facebook takes the picture, title and description from the article's og: tags, so every post
shows the story's image and links to swipe.mn.

Env: FB_PAGE_TOKEN (Page access token, secret), FB_PAGE_ID (optional), SITE_URL (default https://swipe.mn),
     FB_PER_DAY (default 10).
Prints the number of posts made.
"""
import datetime as dt, json, os, pathlib, re, sys, urllib.error, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
POSTS = ROOT / "content" / "posts"
STATE = ROOT / "content" / "state" / "fb_posted.json"
UB = dt.timezone(dt.timedelta(hours=8))
G = "https://graph.facebook.com/v27.0"
SITE = (os.environ.get("SITE_URL") or "https://swipe.mn").rstrip("/")
PER_DAY = int(os.environ.get("FB_PER_DAY") or "14")

raw = os.environ.get("FB_PAGE_TOKEN", "").strip()
m = re.search(r"EAA[A-Za-z0-9]+", raw)  # tolerate quotes / extra text around the token
TOKEN = m.group(0) if m else raw
PAGE = re.sub(r"\D", "", os.environ.get("FB_PAGE_ID", ""))


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def call(path, params, post=True):
    params = {**params, "access_token": TOKEN}
    data = urllib.parse.urlencode(params).encode()
    url = f"{G}/{path}"
    req = urllib.request.Request(url, data=data) if post else urllib.request.Request(url + "?" + data.decode())
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as ex:
        body = ex.read()[:400].decode("utf-8", "replace")
        body = body.replace(TOKEN, "***") if TOKEN else body
        raise RuntimeError(f"HTTP {ex.code}: {body}") from None


def main():
    if not TOKEN:
        log("FB_PAGE_TOKEN missing; skipping")
        print(0)
        return
    page = PAGE
    if not page:
        page = call("me", {"fields": "id,name"}, post=False)["id"]
    today = dt.datetime.now(UB).strftime("%Y%m%d")
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    done = set(state.get(today, []))
    if len(done) >= PER_DAY:
        log("daily quota reached")
        print(0)
        return
    todo = []
    # morning stories (auto<date>-NN) and stories the editor added by hand today (<date>-HHMMSS)
    for f in sorted(list(POSTS.glob(f"auto{today}-*.json")) + list(POSTS.glob(f"{today}-*.json"))):
        p = json.loads(f.read_text(encoding="utf-8"))
        if f.stem in done or p.get("draft") or p.get("noFacebook"):
            continue
        todo.append((f.stem, p))
    if not todo:
        log("nothing new to post")
        print(0)
        return
    # stories that already have their picture first (Facebook shows it), featured first, then in order
    todo.sort(key=lambda x: (not x[1].get("image"), x[0].startswith("auto"), not x[1].get("featured"), x[0]))
    stem, p = todo[0]
    link = f"{SITE}/a/{stem}/"
    try:  # make Facebook (re)read the og: tags so the picture shows
        call("", {"id": link, "scrape": "true"})
    except Exception as ex:
        log("scrape warn:", str(ex)[:200])
    # the link card already shows the title, so the text carries the summary + a call to follow
    emo = {"politics": "🏛", "economy": "📊", "society": "📰", "sport": "🏅", "tech": "💡",
           "culture": "🎭", "youth": "🔥", "trading": "📈"}.get(p.get("cat"), "📰")
    tags = {"politics": "#Улс_төр", "economy": "#Эдийн_засаг", "society": "#Нийгэм", "sport": "#Спорт",
            "tech": "#Технологи", "culture": "#Соёл", "youth": "#Залуучууд", "trading": "#Арилжаа"}.get(p.get("cat"), "")
    msg = f"{emo} {(p.get('dek') or p.get('title', '')).strip()}\n\n👉 Дэлгэрэнгүйг доорх холбоосоор уншаарай.\n" \
          f"🔔 Өдөр бүрийн шинэ мэдээг алгасахгүйн тулд Swipe.mn хуудсыг дагаарай!\n\n#Swipe #Мэдээ #Монгол {tags}".rstrip()
    res = call(f"{page}/feed", {"message": msg, "link": link})
    log("posted", stem, res.get("id"))
    state = {k: v for k, v in state.items() if k >= (dt.datetime.now(UB) - dt.timedelta(days=7)).strftime("%Y%m%d")}
    state.setdefault(today, []).append(stem)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n")
    print(1)


if __name__ == "__main__":
    main()
