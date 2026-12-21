// Swipe /admin login: GitHub OAuth for Sveltia CMS (Decap/Netlify CMS message protocol).
// Env: GITHUB_CLIENT_ID (var), GITHUB_CLIENT_SECRET (secret), ALLOWED_ORIGIN (var, e.g. https://swipe.mn)
const page = (body) =>
  new Response(`<!doctype html><meta charset="utf-8"><title>Swipe</title><body style="font-family:sans-serif;background:#070b1a;color:#fff;display:grid;place-items:center;height:100vh">${body}</body>`,
    { headers: { "content-type": "text/html; charset=utf-8" } });

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    const origin = env.ALLOWED_ORIGIN || "https://swipe.mn";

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
