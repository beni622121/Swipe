// Swipe /admin login: GitHub OAuth for Sveltia CMS (Decap/Netlify CMS message protocol).
// Env: GITHUB_CLIENT_ID (var), GITHUB_CLIENT_SECRET (secret), ALLOWED_ORIGIN (var, e.g. https://swipe.mn)
const page = (body) =>
  new Response(`<!doctype html><meta charset="utf-8"><title>Swipe</title><body style="font-family:sans-serif;background:#070b1a;color:#fff;display:grid;place-items:center;height:100vh">${body}</body>`,
    { headers: { "content-type": "text/html; charset=utf-8" } });


const REPO = "beni622121/Swipe";
const CATS = ["politics", "economy", "society", "sport", "tech", "culture", "youth", "trading"];
const cors = (origin) => ({
  "access-control-allow-origin": origin,
  "access-control-allow-methods": "POST, OPTIONS",
  "access-control-allow-headers": "content-type, x-swipe-code",
  "access-control-max-age": "86400",
});
const json = (obj, status, origin) =>
  new Response(JSON.stringify(obj), { status, headers: { "content-type": "application/json; charset=utf-8", ...cors(origin) } });

async function sha256(text) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function staffFor(code, env) {
  let list = [];
  try { list = JSON.parse(env.STAFF || "[]"); } catch (e) {}
  const h = await sha256(String(code || "").trim());
  return list.find((x) => x.hash === h) || null;
}

async function gh(env, path, body) {
  const r = await fetch(`https://api.github.com/repos/${REPO}/contents/${path}`, {
    method: "PUT",
    headers: {
      authorization: `Bearer ${env.GH_TOKEN}`,
      accept: "application/vnd.github+json",
      "user-agent": "swipe-editor",
      "content-type": "application/json",
    },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`GitHub ${r.status}: ${(await r.text()).slice(0, 200)}`);
  return r.json();
}

function b64utf8(s) {
  const bytes = new TextEncoder().encode(s);
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(bin);
}

async function handlePost(req, env, origin) {
  if (!env.GH_TOKEN) return json({ error: "Сервер бүрэн тохируулагдаагүй байна." }, 500, origin);
  const who = await staffFor(req.headers.get("x-swipe-code"), env);
  if (!who) { await new Promise((r) => setTimeout(r, 1500)); return json({ error: "Нэвтрэх код буруу байна." }, 401, origin); }
  let d;
  try { d = await req.json(); } catch (e) { return json({ error: "Өгөгдөл буруу." }, 400, origin); }
  if (d.check) return json({ ok: true, name: who.name }, 200, origin);
  const title = String(d.title || "").trim();
  const body = String(d.body || "").trim();
  if (title.length < 5) return json({ error: "Гарчиг хэтэрхий богино байна." }, 400, origin);
  if (body.length < 20) return json({ error: "Мэдээний текст хэтэрхий богино байна." }, 400, origin);
  const now = new Date(Date.now() + 8 * 3600 * 1000); // Ulaanbaatar time
  const pad = (n) => String(n).padStart(2, "0");
  const ymd = `${now.getUTCFullYear()}${pad(now.getUTCMonth() + 1)}${pad(now.getUTCDate())}`;
  const id = `${ymd}-${pad(now.getUTCHours())}${pad(now.getUTCMinutes())}${pad(now.getUTCSeconds())}`;
  const iso = `${now.getUTCFullYear()}-${pad(now.getUTCMonth() + 1)}-${pad(now.getUTCDate())}T${pad(now.getUTCHours())}:${pad(now.getUTCMinutes())}:00+08:00`;
  const post = {
    title,
    dek: String(d.dek || "").trim(),
    cat: CATS.includes(d.cat) ? d.cat : "society",
    date: iso,
    byline: who.byline || (who.name ? `${who.name} · Swipe` : "Swipe редакц"),
    embed: String(d.embed || "").trim(),
    featured: !!d.featured,
    draft: !!d.draft,
    body,
  };
  if (d.image && typeof d.image === "string" && d.image.startsWith("data:image/")) {
    const b64 = d.image.split(",")[1] || "";
    if (b64.length > 6_000_000) return json({ error: "Зураг хэтэрхий том байна." }, 400, origin);
    const path = `static/uploads/${ymd.slice(0, 4)}/${id}.jpg`;
    await gh(env, path, { message: `Зураг: ${id} (${who.name})`, content: b64, branch: "main" });
    post.image = `/uploads/${ymd.slice(0, 4)}/${id}.jpg`;
    post.imageAlt = String(d.imageAlt || title).trim();
    post.imageCredit = String(d.imageCredit || "").trim() ? `Зураг: ${String(d.imageCredit).trim()}` : "";
  }
  await gh(env, `content/posts/${id}.json`, {
    message: `Шинэ мэдээ: ${title.slice(0, 60)} (${who.name})`,
    content: b64utf8(JSON.stringify(post, null, 2) + "\n"),
    branch: "main",
  });
  return json({ ok: true, id, url: `https://swipe.mn/a/${id}/` }, 200, origin);
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    const origin = env.ALLOWED_ORIGIN || "https://swipe.mn";

    if (url.pathname === "/api/post") {
      if (req.method === "OPTIONS") return new Response(null, { headers: cors(origin) });
      if (req.method !== "POST") return json({ error: "POST only" }, 405, origin);
      try { return await handlePost(req, env, origin); }
      catch (e) { return json({ error: "Хадгалж чадсангүй: " + String(e.message || e).slice(0, 200) }, 500, origin); }
    }

    if (url.pathname === "/auth") {
      const state = crypto.randomUUID();
      const gh = new URL("https://github.com/login/oauth/authorize");
      gh.searchParams.set("client_id", env.GITHUB_CLIENT_ID);
      gh.searchParams.set("scope", url.searchParams.get("scope") || "public_repo");
      gh.searchParams.set("state", state);
      gh.searchParams.set("redirect_uri", `${url.origin}/callback`);
      return new Response(null, {
        status: 302,
        headers: {
          location: gh.toString(),
          "set-cookie": `st=${state}; Path=/; Max-Age=600; HttpOnly; Secure; SameSite=Lax`,
        },
      });
    }

    if (url.pathname === "/callback") {
      const cookie = req.headers.get("cookie") || "";
      const st = (cookie.match(/(?:^|;\s*)st=([^;]+)/) || [])[1];
      if (!st || st !== url.searchParams.get("state")) return page("Нэвтрэх хугацаа дууссан. Дахин оролдоно уу.");
      const r = await fetch("https://github.com/login/oauth/access_token", {
        method: "POST",
        headers: { accept: "application/json", "content-type": "application/json" },
        body: JSON.stringify({
          client_id: env.GITHUB_CLIENT_ID,
          client_secret: env.GITHUB_CLIENT_SECRET,
          code: url.searchParams.get("code"),
          redirect_uri: `${url.origin}/callback`,
        }),
      });
      const data = await r.json();
      const ok = !!data.access_token;
      const msg = ok
        ? "authorization:github:success:" + JSON.stringify({ token: data.access_token, provider: "github" })
        : "authorization:github:error:" + JSON.stringify({ message: data.error_description || "login failed" });
      return page(`<p>${ok ? "Амжилттай нэвтэрлээ…" : "Нэвтэрч чадсангүй."}</p><script>
(function () {
  var target = ${JSON.stringify(origin)};
  function done(e) {
    if (e.origin !== target) return;
    window.opener.postMessage(${JSON.stringify(msg)}, target);
    window.removeEventListener("message", done);
    setTimeout(function () { window.close(); }, 300);
  }
  window.addEventListener("message", done, false);
  if (window.opener) window.opener.postMessage("authorizing:github", target);
})();
</script>`);
    }

    return page("Swipe нэвтрэх үйлчилгээ");
  },
};
