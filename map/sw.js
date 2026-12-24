// Lets the atlas open without signal once it's installed on a Home Screen (the page only starts this there; see `app`
// in mapbuilder/template.html). It keeps one whole version of the site: offline.json (mapbuilder/webapp.py) lists the
// files with a fingerprint of each. A new version is downloaded beside the old one, only what changed, checked against
// its fingerprints, and used once all of it is here; so the saved copy is never half old and half new. The old one stays
// while a page of that version is open. With a connection, the page itself comes from the site when there's a newer one.
const PREFIX = "atlas-", FONTS = "fonts", HERE = new URL("./", self.location).href;
const at = path => HERE + path;
const within = (ms, work) => { const stop = new AbortController(), t = setTimeout(() => stop.abort(), ms); return work(stop.signal).finally(() => clearTimeout(t)); };

self.addEventListener("install", e => e.waitUntil(self.skipWaiting()));
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

// the saved version, if one is complete (its list is put in last): the latest saved, if there are two
async function saved() {
  let best = null;
  for (const name of await caches.keys()) if (name.startsWith(PREFIX)) {
    const cache = await caches.open(name), list = await cache.match(at("offline.json"));
    if (list) { const x = { name, cache, ...(await list.json()) }; if (!best || x.at > best.at) best = x; }
  }
  return best;
}
// what the site has now; null when it can't be reached
const latest = ms => within(ms, async signal => { const r = await fetch(at("offline.json?t=" + Date.now()), { cache: "no-store", signal }); return r.ok ? await r.json() : null; }).catch(() => null);

let saving = null;
const save = page => saving || (saving = saveNow(page).finally(() => { saving = null; }));
// drop the versions nothing needs: not in `keep`, and only when there's no other window that might be reading one
async function tidy(...keep) {
  if ((await self.clients.matchAll({ type: "window" })).length > 1) return;
  for (const name of await caches.keys()) if (name.startsWith(PREFIX) && !keep.includes(name)) await caches.delete(name);
}
async function saveNow(page) {  // page: the version of the page asking
  const want = await latest(20000), have = await saved();
  if (!want || !want.v) return { v: have && have.v, state: "offline" };
  const name = PREFIX + want.v; await tidy(name, PREFIX + page, have && have.name);
  if (have && have.v === want.v) return { v: have.v, state: "saved" };
  const cache = await caches.open(name), todo = Object.entries(want.files);
  const one = async ([path, print]) => {
    if (await cache.match(at(path))) return;  // from a download that was cut short
    if (have && have.files[path] === print) { const same = await have.cache.match(at(path)); if (same) return cache.put(at(path), same); }
    const r = await within(60000, async signal => { const x = await fetch(at(path + "?v=" + want.v), { cache: "no-store", signal }); if (!x.ok) throw new Error("HTTP " + x.status); return { type: x.headers.get("content-type") || "", body: await x.arrayBuffer() }; });
    const got = [...new Uint8Array(await crypto.subtle.digest("SHA-256", r.body))].map(b => b.toString(16).padStart(2, "0")).join("");
    if (got !== print) throw new Error(path + " isn't the version listed");  // the site is being updated: next time
    await cache.put(at(path), new Response(r.body, { headers: { "content-type": r.type } }));
  };
  // each file gets a second go: one failed download in sixty shouldn't cost the whole copy
  try { await Promise.all([...Array(6)].map(async () => { while (todo.length) { const x = todo.shift(); await one(x).catch(() => one(x)); } })); }
  catch (e) { return { v: have && have.v, state: "partial" }; }
  await cache.put(at("offline.json"), new Response(JSON.stringify({ ...want, at: Date.now() }), { headers: { "content-type": "application/json" } }));
  await tidy(name, PREFIX + page);
  return { v: want.v, state: "saved" };
}
// the lettering: the sheet the page links to, and its files for western European letters
async function saveFonts(css) {
  const cache = await caches.open(FONTS); if (await cache.match(css)) return;
  const r = await fetch(css); if (!r.ok) return;
  const text = await r.clone().text(), urls = [...text.matchAll(/\/\* latin(?:-ext)? \*\/[^}]*?url\((https:[^)]+)\)/g)].map(m => m[1]);
  await Promise.all(urls.map(async u => { const f = await fetch(u); if (f.ok) await cache.put(u, f); else throw new Error("font"); }));
  await cache.put(css, r);
}
self.addEventListener("message", e => {
  const m = e.data || {}; if (m.do !== "save") return;
  e.waitUntil(Promise.all([save(m.page).catch(() => ({ v: null, state: "partial" })).then(x => e.ports[0] && e.ports[0].postMessage(x)), m.fonts ? saveFonts(m.fonts).catch(() => {}) : null]));
});

// the page: the saved one straight away when the site has nothing newer, or can't be reached in a moment
async function page(request) {
  const have = await saved(); if (!have) return fetch(request);
  const now = await latest(2500);
  if (now && now.v !== have.v) try {  // all of it within 5 s, or the saved one: a weak signal shouldn't mean a blank screen
    const r = await within(5000, async signal => { const x = await fetch(at(""), { cache: "no-cache", signal }); return x.ok && new Response(await x.arrayBuffer(), { headers: { "content-type": "text/html; charset=utf-8" } }); });
    if (r) return r;
  } catch (e) {}
  return (await have.cache.match(at("index.html"))) || fetch(request);
}
// a file the page asked for: from the saved copy of the page's own version, otherwise from the site, and never from
// another version (the page tries again by itself). Icons and the like are asked for without one: any copy will do
async function file(request, url) {
  const path = at(url.pathname.slice(new URL(HERE).pathname.length)), v = url.searchParams.get("v");
  const own = v && await caches.match(path, { cacheName: PREFIX + v }); if (own) return own;
  const have = v ? null : await saved(), mine = have && await have.cache.match(path);
  try { const r = await within(15000, signal => fetch(request, { signal })); if (r.ok || !mine) return r; } catch (e) { if (!mine) throw e; }
  return mine;
}
const font = async request => (await (await caches.open(FONTS)).match(request.url)) || fetch(request);

self.addEventListener("fetch", e => {
  const { request } = e, url = new URL(request.url); if (request.method !== "GET") return;
  if (url.hostname === "fonts.googleapis.com" || url.hostname === "fonts.gstatic.com") { e.respondWith(font(request)); return; }
  if (!url.href.startsWith(HERE)) return;
  const path = url.href.slice(HERE.length).split(/[?#]/)[0];
  if (request.mode === "navigate") { if (path === "" || path === "index.html") e.respondWith(page(request)); return; }
  if (path !== "offline.json" && path !== "sw.js" && /\.(json|png|webmanifest)$/.test(path)) e.respondWith(file(request, url));
});
