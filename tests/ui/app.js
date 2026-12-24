// The atlas installed on a Home Screen (map/sw.js, mapbuilder/webapp.py) and the guide behind the ? button.
//   node tests/ui/app.js <outdir>
// Publishes the built site to a folder of its own and serves it here, so it can go down, slow down or be updated.
process.env.PW_EXPERIMENTAL_SERVICE_WORKER_NETWORK_EVENTS = '1';  // so the worker's requests for the lettering can be answered here too
const { chromium, devices } = require('playwright');
const { execFileSync } = require('child_process');
const http = require('http'), fs = require('fs'), path = require('path');
const OUT = process.argv[2] || 'app_out', ROOT = path.join(__dirname, '..', '..');
fs.rmSync(path.join(OUT, 'sites'), { recursive: true, force: true }); fs.mkdirSync(path.join(OUT, 'sites'), { recursive: true });
const publish = (name, change) => { const src = path.join(OUT, 'sites', name + '-src'), out = path.join(OUT, 'sites', name);
  fs.cpSync(path.join(ROOT, 'map'), src, { recursive: true, filter: f => !/control_raw|review|water|world|early/.test(path.relative(path.join(ROOT, 'map'), f)) }); if (change) change(src);
  execFileSync('python3', ['-m', 'mapbuilder.webapp', path.resolve(src), path.resolve(out)], { cwd: ROOT }); return out; };
const versionOf = dir => JSON.parse(fs.readFileSync(path.join(dir, 'offline.json'))).v;
const KIND = { html: 'text/html; charset=utf-8', json: 'application/json', js: 'text/javascript', png: 'image/png', webmanifest: 'application/manifest+json' };
function serve() {
  const s = { dir: '', down: false, fail: {}, slow: () => 0, from: {}, log: [] };
  const web = http.createServer((q, r) => { const u = new URL(q.url, 'http://x'), f = u.pathname.slice(1) || 'index.html'; s.log.push(f);
    if (s.down) return q.socket.destroy();
    if (s.fail[f]-- > 0) { r.writeHead(503); return r.end(); }  // (Chrome retries a dropped connection by itself)
    setTimeout(() => { try { const b = fs.readFileSync(path.join(s.from[f] || s.dir, f)); r.writeHead(200, { 'content-type': KIND[f.split('.').pop()] || 'text/plain' }); r.end(b); } catch (e) { r.writeHead(404); r.end(); } }, s.slow(f)); });
  return new Promise(ok => web.listen(0, () => { s.url = `http://localhost:${web.address().port}/`; s.drop = () => web.closeAllConnections(); s.close = () => web.closeAllConnections() || web.close(); ok(s); }));
}
const fails = [], said = [];
const check = (ok, what) => { (ok ? said : fails).push(what); console.log((ok ? 'ok    ' : 'FAIL  ') + what); };
(async () => {
  const one = publish('one'), two = publish('two', d => { const f = path.join(d, 'season_summaries.json'); fs.writeFileSync(f, fs.readFileSync(f, 'utf8') + ' ');
    const g = path.join(d, 'summaries', 's5.json'); fs.writeFileSync(g, JSON.stringify({ ...JSON.parse(fs.readFileSync(g)), NEWER: {} })); });
  const b = await chromium.launch(), list = JSON.parse(fs.readFileSync(path.join(one, 'offline.json'))).files;
  const errs = [];
  const open = async (device, app, opts = {}) => { const c = await b.newContext({ ...device, ...opts });
    c.fonts = true;
    await c.route(/fonts\.(googleapis|gstatic)\.com/, r => !c.fonts ? r.abort() : r.request().url().includes('googleapis')
      ? r.fulfill({ contentType: 'text/css', headers: { 'access-control-allow-origin': '*' }, body: ['cyrillic', 'latin-ext', 'latin'].map(x => `/* ${x} */\n@font-face { font-family: 'T'; src: url(https://fonts.gstatic.com/${x}.woff2) format('woff2'); }\n`).join('') })
      : r.fulfill({ contentType: 'font/woff2', headers: { 'access-control-allow-origin': '*' }, body: 'x' }));
    if (app) await c.addInitScript(() => Object.defineProperty(navigator, 'standalone', { value: true }));
    const p = await c.newPage(); p.on('pageerror', e => errs.push(e.message)); return p; };
  const ready = async p => { await p.waitForSelector('#loading', { state: 'detached', timeout: 20000 }); await p.waitForTimeout(500); };
  const version = p => p.evaluate(() => document.querySelector('meta[name="atlas-version"]').content);
  const holds = p => p.evaluate(async () => { const out = {}; for (const n of await caches.keys()) out[n] = (await (await caches.open(n)).keys()).map(r => new URL(r.url).pathname.slice(1)); return out; });
  const savedAs = async (p, v) => { for (let i = 0; i < 80; i++) { const h = await holds(p); if ((h['atlas-' + v] || []).includes('offline.json')) return h; await p.waitForTimeout(250); } return holds(p); };
  const shot = (p, n) => p.screenshot({ path: path.join(OUT, n + '.png') });
  const v1 = versionOf(one), v2 = versionOf(two), PHONE = devices['iPhone 13'];

  const visitor = async () => {
    const s = await serve(); s.dir = one; const p = await open(PHONE, false); await p.goto(s.url); await ready(p); await p.waitForTimeout(1500);
    check(await p.evaluate(async () => !(await navigator.serviceWorker.getRegistrations()).length && !(await caches.keys()).length) && !s.log.includes('sw.js'), 'an ordinary visit saves nothing and starts no worker');
    const man = await p.evaluate(async () => { const l = document.querySelector('link[rel=manifest]').href, m = await (await fetch(l)).json(); const xs = [...m.icons.map(i => new URL(i.src, l).href), ...[...document.querySelectorAll('link[rel=icon],link[rel=apple-touch-icon]')].map(x => x.href)];
      return Promise.all(xs.map(async u => { const i = new Image(); i.src = u; await i.decode(); return i.width; })); });
    check(man.join() === '192,512,512,32,192,180', 'the app settings and every icon load: ' + man);
    await p.tap('#help-open'); await p.waitForTimeout(400); await shot(p, 'help_iphone');
    check(await p.locator('#help').isVisible(), '? opens the guide');
    const steps = p.locator('#help-app ol').first(); check(/Safari/.test(await steps.textContent()), 'an iPhone is told how to add it from Safari');
    await p.tap('#help-jump'); await p.waitForTimeout(300); check(await p.locator('#help-app-h').evaluate(e => { const r = e.getBoundingClientRect(); return r.top > 0 && r.top < innerHeight / 2; }), 'the link near the top goes to the install steps'); await shot(p, 'help_iphone_install');
    await p.getByText('On another device').tap(); await p.waitForTimeout(200); await p.locator('.helpbody').evaluate(e => { e.scrollTop = 1e5; }); await p.waitForTimeout(200); await shot(p, 'help_iphone_end');
    const wide = await p.evaluate(() => { const e = document.querySelector('.helpbody'); return e.scrollWidth - e.clientWidth; }); check(wide <= 0, 'the guide has no sideways scrolling');
    await p.goBack(); await p.waitForTimeout(500);
    check(!(await p.locator('#help').isVisible()) && p.url().startsWith(s.url), 'Back closes the guide and stays on the page');
    await p.tap('#ph-opts'); await p.tap('#help-open'); await p.waitForTimeout(300); await p.touchscreen.tap(5, 5); await p.waitForTimeout(300);
    check(!(await p.locator('#help').isVisible()), 'a tap outside closes the guide');
    await p.tap('#ph-opts'); await p.tap('#theme-dark'); await p.waitForTimeout(300);
    check(await p.evaluate(() => [...document.querySelectorAll('meta[name=theme-color]')].every(m => m.content === '#0f151c')), 'the bar above the app follows the theme chosen');
    await p.tap('#help-open'); await p.waitForTimeout(300); await shot(p, 'help_iphone_dark'); await p.tap('#help-x');
    check(await p.evaluate(() => [...document.querySelectorAll('a[href^="http"]')].every(a => a.target === '_blank')), 'links to other sites open apart from the atlas');
    s.close(); await p.context().close(); };
  const others = async () => {
    const s = await serve(); s.dir = one;
    for (const [n, d] of [['android', devices['Pixel 7']], ['sideways', devices['iPhone 13 landscape']], ['small', { ...PHONE, viewport: { width: 320, height: 568 } }], ['tablet', devices['iPad (gen 7)']], ['desktop', { viewport: { width: 1280, height: 800 } }], ['big', { viewport: { width: 1680, height: 950 } }]]) {
      const p = await open(d, false); await p.goto(s.url); await ready(p); await shot(p, 'header_' + n);
      const wide = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth); check(wide <= 0, n + ': the header fits');
      if (n === 'desktop') { await p.keyboard.press('?'); } else if (d.hasTouch) await p.tap('#help-open'); else await p.click('#help-open');
      await p.waitForTimeout(300); await shot(p, 'help_' + n);
      const r = await p.locator('#help').boundingBox(), w = p.viewportSize(); check(r && r.x >= 0 && r.y >= 0 && r.x + r.width <= w.width && r.y + r.height <= w.height, n + ': the guide fits the screen');
      const told = await p.locator('#help-app ol').first().textContent(); check(n === 'android' ? /⋮/.test(told) : /desktop|big/.test(n) ? /Edge/.test(told) : /Safari/.test(told), n + ': told how to install on this device');
      if (n === 'desktop') { const was = await p.locator('#now').textContent(); await p.keyboard.press('['); check(await p.locator('#now').textContent() === was, 'keys do nothing to the map behind the guide'); await p.keyboard.press('Escape'); await p.waitForTimeout(200); check(!(await p.locator('#help').isVisible()), 'Escape closes the guide'); }
      await p.context().close(); }
    s.close(); };
  const app = async () => {
    const s = await serve(); s.dir = one; s.fail = { 'icons/icon-32.png': 1, 'summaries/s9.json': 1 };  // two downloads fail once
    const p = await open(PHONE, true); await p.goto(s.url); await ready(p);
    let h = await savedAs(p, v1); const kept = h['atlas-' + v1] || [];
    check(Object.keys(list).every(f => kept.includes(f)), `the installed app saves all ${Object.keys(list).length} files, though two fail the first time`);
    check((h.fonts || []).filter(f => /woff2/.test(f)).sort().join() === 'latin-ext.woff2,latin.woff2' && h.fonts.length === 3, 'and the lettering, for our alphabet: ' + h.fonts);
    p.context().fonts = false;
    s.down = true; s.log.length = 0; const t0 = Date.now(); await p.goto(s.url); await ready(p); check(Date.now() - t0 < 12000, `opens with no connection (${((Date.now() - t0) / 1000).toFixed(1)} s)`);
    check(await p.evaluate(() => fetch(document.querySelector('link[href*=googleapis]').href).then(r => r.text()).then(t => t.includes('font-face'), () => false)), 'with its lettering');
    await p.waitForSelector('.notice'); check(/saved map/.test(await p.locator('.notice').textContent()), 'and says it is the saved map'); await shot(p, 'offline');
    await p.tap('#ph-search'); await p.fill('#q', 'Feroz'); await p.waitForTimeout(500); await p.locator('#results button').first().tap(); await p.waitForTimeout(900); await shot(p, 'offline_place');
    check((await p.locator('#pbody').textContent()).includes('Overview'), 'with no connection a place still has its summary');
    for (let i = 0; i < 6; i++) await p.tap('#prev'); await p.waitForTimeout(800); const seasonFile = await p.evaluate(() => fetch('summaries/s5.json').then(r => r.json()).then(x => Object.keys(x).length)); check(seasonFile > 0, 'and an early season its events');
    await p.tap('#help-open'); await p.locator('#help-app-h').evaluate(e => e.scrollIntoView()); await p.waitForTimeout(200); await shot(p, 'help_installed'); check(/whole map is saved/.test(await p.locator('#help-app').textContent()), 'the guide says the map is saved'); await p.tap('#help-x'); await p.waitForTimeout(600);  // closing it steps back in the history: let that finish before opening the page again
    // a new version is out
    s.down = false; s.dir = two; s.log.length = 0; await p.goto(s.url); await ready(p); check(await version(p) === v2, 'with a connection the new version opens at once');
    h = await savedAs(p, v2); check(!h['atlas-' + v1] && (h['atlas-' + v2] || []).length === Object.keys(list).length + 1, 'the new version replaces the saved one');
    const got = s.log.filter(f => /s\d+\.json|fight_/.test(f) && f !== 'summaries/s5.json'); check(!got.length, 'and only what changed is downloaded' + (got.length ? ': ' + got : ''));
    // a page whose version isn't saved yet, when the connection goes: no file from another version
    s.down = true; check(await p.evaluate(() => fetch('summaries/s5.json?v=notsaved').then(() => false, () => true)) && await p.evaluate(() => fetch('icons/icon-192.png').then(r => r.ok, () => false)), 'without a connection a page never gets another version\'s file'); s.down = false;
    // the site mid-update: the list is new, a file is not
    s.dir = one; s.from['season_summaries.json'] = two; await p.goto(s.url); await ready(p); await p.waitForTimeout(3000); h = await holds(p);
    check((h['atlas-' + v2] || []).includes('offline.json') && !(h['atlas-' + v1] || []).includes('offline.json'), 'a half-updated site never becomes the saved copy');
    s.down = true; await p.goto(s.url); await ready(p); check(await version(p) === v2, 'and the last whole version still opens offline');
    s.close(); await p.context().close(); };
  const cut = async () => {  // the connection goes during the very first save, then comes back
    const s = await serve(); s.dir = one; s.slow = f => /^summaries\/s4/.test(f) ? 60000 : 0; const p = await open(PHONE, true); await p.goto(s.url); await ready(p); await p.waitForTimeout(1500);
    const told = async () => { await p.tap('#help-open'); const t = await p.locator('#help-app').textContent(); await p.tap('#help-x'); return t; };
    s.down = true; s.drop(); await p.waitForTimeout(1500); await p.evaluate(() => dispatchEvent(new Event('online'))); await p.waitForTimeout(1500);
    check(/isn't fully saved/.test(await told()) && !(await p.locator('.notice').count()), 'a first save cut short is never called saved');
    s.down = false; s.slow = () => 0; s.log.length = 0; await p.evaluate(() => dispatchEvent(new Event('online'))); await savedAs(p, v1); await p.waitForTimeout(400);
    check(/whole map is saved/.test(await told()) && !s.log.includes('fight_summaries.json'), 'and carries on from where it stopped');
    s.close(); await p.context().close(); };
  const weak = async () => {
    const s = await serve(); s.dir = one; const p = await open(PHONE, true); await p.goto(s.url); await ready(p); await savedAs(p, v1);
    // an update while the app is open
    s.dir = two; await p.evaluate(() => dispatchEvent(new Event('online'))); await p.waitForSelector('.notice .go', { timeout: 20000 }); await shot(p, 'update_ready');
    const five = v => p.evaluate(v => fetch('summaries/s5.json?v=' + v).then(r => r.json()).then(x => 'NEWER' in x), v);
    check(!(await five(v1)) && await five(v2), 'until then, the open page still gets the files of its own version'); s.down = true; check(!(await five(v1)), 'without a connection too'); s.down = false;
    check(await version(p) === v1, 'an update never reloads the page by itself'); await p.tap('.notice .go'); await p.waitForTimeout(1500); await ready(p); check(await version(p) === v2, 'Update shows the new version');
    await p.waitForTimeout(1500); check(!(await holds(p))['atlas-' + v1], 'and the old one is then removed');
    // a signal too weak for the page: the saved one, soon, then the offer
    s.dir = one; s.slow = f => f === 'index.html' ? 30000 : 0; const t0 = Date.now(); await p.goto(s.url); await ready(p); const took = Date.now() - t0;
    check(took < 12000 && await version(p) === v2, `on a weak signal the saved map opens (${(took / 1000).toFixed(1)} s)`);
    s.slow = f => 60000; const t1 = Date.now(); await p.goto(s.url); await ready(p); check(Date.now() - t1 < 8000, `on a signal that never answers, too (${((Date.now() - t1) / 1000).toFixed(1)} s)`);
    s.close(); await p.context().close(); };
  const run = (n, f) => f().catch(e => check(false, `${n} stopped: ${e.message.split('\n')[0]}`));
  await Promise.all([run('visitor', visitor), run('others', others), run('app', app), run('weak', weak), run('cut', cut)]);
  // every file the page asks for is on the list
  const page = fs.readFileSync(path.join(ROOT, 'mapbuilder', 'template.html'), 'utf8'), asked = [...page.matchAll(/download\("([^"]+)"/g)].map(m => m[1]);
  check(asked.length >= 6 && asked.every(f => list[f]), `every download of the page is saved for offline use (${asked.length})`);
  check(!errs.length, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 3) : ''));
  fs.rmSync(path.join(OUT, 'sites'), { recursive: true, force: true });
  fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify({ fails, passed: said.length }, null, 1));
  console.log(`${said.length} passed, ${fails.length} failed`); await b.close(); process.exit(fails.length ? 1 : 0);
})();
