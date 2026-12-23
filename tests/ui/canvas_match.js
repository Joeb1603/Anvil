// On a phone the map on screen is drawn by the page onto a canvas, from the live (SVG) map under it. This compares the
// two, state by state: it fails if they differ over more than a sliver of the map, which means something on the live
// map isn't drawn, or is drawn wrongly, on phones.
//   cd map && python3 -m http.server 8767 &      then      node tests/ui/canvas_match.js OUTDIR [port]
// Saves canvas, live and difference side by side for each state (OUTDIR/*.png) and OUTDIR/report.json. Read them: a
// faint speckle of differences is only smoothing; a name, line or patch is a fault.
const { chromium, devices } = require('playwright');
const fs = require('fs');
const OUT = process.argv[2] || 'canvas_match', PORT = process.argv[3] || 8767;
fs.mkdirSync(OUT, { recursive: true });
const LIMIT = 0.12;  // per cent of the map's pixels that may differ clearly
(async () => {
  const b = await chromium.launch(), problems = [], rows = [];
  const run = async (theme, device, old) => {
    const ctx = await b.newContext({ ...devices[device], colorScheme: theme }), p = await ctx.newPage(), tag = theme + (/landscape/.test(device) ? '_side' : '') + (old ? '_older' : '');
    // an older Safari can't space out letters on a canvas, so the page does it itself
    if (old) await p.addInitScript(() => { delete CanvasRenderingContext2D.prototype.letterSpacing; });
    p.on('pageerror', e => problems.push(`${tag}: page error ${e.message}`)); p.on('console', m => { if (m.type() === 'warning' && !/readback/.test(m.text())) problems.push(`${tag}: ${m.text()}`); });
    await p.goto(`http://localhost:${PORT}/index.html`); await p.waitForLoadState('networkidle', { timeout: 6000 }).catch(() => {});
    const settle = async () => { await p.waitForTimeout(500); await p.waitForFunction(() => document.querySelector('.bake[data-ready]'), null, { timeout: 15000 }).catch(() => problems.push(`${tag}: the canvas was never finished`)); await p.waitForTimeout(150); };
    const compare = async name => {
      await settle(); const clip = await p.locator('#map').boundingBox();
      const shot = () => p.screenshot({ clip, animations: 'disabled' });
      const mine = await shot();
      await p.addStyleTag({ content: '#map{opacity:1!important}.bake{visibility:hidden!important}' }).then(h => h.evaluate(e => { e.id = 'livemap'; })); await p.waitForTimeout(250);
      const live = await shot(); await p.evaluate(() => document.getElementById('livemap').remove());
      // a join between two things drawn shows as a hairline too faint for the comparison: look for one on the plain
      // background past the edge of the known world, where every pixel should be the same
      const lines = await p.evaluate(() => { const c = window.__atlas.painter.front, g = c.getContext('2d'), d = g.getImageData(0, 0, c.width, c.height).data, W = c.width, H = c.height, at = (x, y) => (y * W + x) * 4; let n = 0;
        const bg = getComputedStyle(document.getElementById('mapwrap')).backgroundColor.match(/\d+/g).map(Number), plain = a => Math.abs(d[a] - bg[0]) + Math.abs(d[a + 1] - bg[1]) + Math.abs(d[a + 2] - bg[2]) < 3;
        const same = (a, b) => Math.abs(d[a] - d[b]) + Math.abs(d[a + 1] - d[b + 1]) + Math.abs(d[a + 2] - d[b + 2]) < 2;
        for (let y = 3; y < H - 3; y++) { let run = 0; for (let x = 0; x < W; x += 2) run += plain(at(x, y - 3)) && plain(at(x, y + 3)) && !same(at(x, y), at(x, y + 3)) ? 1 : 0; if (run > W * 0.2) n++; }
        for (let x = 3; x < W - 3; x++) { let run = 0; for (let y = 0; y < H; y += 2) run += plain(at(x - 3, y)) && plain(at(x + 3, y)) && !same(at(x, y), at(x + 3, y)) ? 1 : 0; if (run > H * 0.2) n++; } return n; });
      if (lines) problems.push(`${tag}_${name}: ${lines} hairline(s) across the empty background`);
      const page = await ctx.browser().newPage();
      const res = await page.evaluate(async ([a, c]) => { const load = async s => { const i = new Image(); i.src = 'data:image/png;base64,' + s; await i.decode(); return i; };
        const A = await load(a), C = await load(c), w = A.width, h = A.height, cv = document.createElement('canvas'); cv.width = 3 * w; cv.height = h; const g = cv.getContext('2d', { willReadFrequently: true });
        // at a third of the size, each pixel against its neighbours on the other map, so text or a line a pixel over isn't counted
        const W = Math.round(w / 3), H = Math.round(h / 3), data = i => { g.clearRect(0, 0, w, h); g.imageSmoothingQuality = 'high'; g.drawImage(i, 0, 0, W, H); return g.getImageData(0, 0, W, H).data; };
        const x = data(A), y = data(C), out = g.createImageData(W, H); let n = 0;
        const off = (P, Q, X, Y) => { let worst = 0; for (let c = 0; c < 3; c++) { let lo = 255, hi = 0; for (let j = Math.max(0, Y - 1); j <= Math.min(H - 1, Y + 1); j++) for (let i = Math.max(0, X - 1); i <= Math.min(W - 1, X + 1); i++) { const v = Q[(j * W + i) * 4 + c]; if (v < lo) lo = v; if (v > hi) hi = v; }
          const v = P[(Y * W + X) * 4 + c]; worst = Math.max(worst, lo - v, v - hi); } return worst; };
        for (let Y = 0; Y < H; Y++) for (let X = 0; X < W; X++) { const d = Math.max(off(x, y, X, Y), off(y, x, X, Y)), i = (Y * W + X) * 4; if (d > 30) n++; out.data[i] = out.data[i + 1] = out.data[i + 2] = Math.min(255, d * 4); out.data[i + 3] = 255; }
        g.drawImage(A, 0, 0); g.drawImage(C, w, 0); g.putImageData(out, 2 * w, 0); return { pct: 100 * n / (W * H), png: cv.toDataURL('image/png').split(',')[1] }; }, [mine.toString('base64'), live.toString('base64')]);
      await page.close(); fs.writeFileSync(`${OUT}/${tag}_${name}.png`, Buffer.from(res.png, 'base64')); rows.push({ name: `${tag}_${name}`, pct: +res.pct.toFixed(2) });
      if (res.pct > LIMIT) problems.push(`${tag}_${name}: ${res.pct.toFixed(1)}% of the map differs from the live map`);
    };
    const tap = async (id, n = 1) => { for (let i = 0; i < n; i++) { await p.locator(id).tap(); await p.waitForTimeout(150); } };
    await compare('home'); await tap('#zin', 4); await compare('territories'); await tap('#zin', 4); await compare('regions');
    await p.evaluate(() => window.__atlas.select(window.__atlas.st.sel ? null : 'Mournwold', '', false, true)); await compare('selected');
    await p.evaluate(() => window.__atlas.peek && window.__atlas.select(null)); await tap('#zreset');
    await p.evaluate(() => window.__atlas.pickNation('Navarr', 'list')); await compare('nation_faded');
    await p.evaluate(() => window.__atlas.select(null)); await tap('#zreset'); await p.locator('#prev').tap(); await compare('season_before');
    await p.evaluate(() => { document.documentElement.setAttribute('data-cb', ''); }); await tap('#zin', 3);
    await compare('colour_blind_palette'); await ctx.close();
  };
  await Promise.all([run('light', 'iPhone 13'), run('dark', 'iPhone 13'), run('light', 'iPhone 13 landscape'), run('light', 'iPhone 13', true)]);
  await b.close();
  rows.forEach(r => console.log(`${r.pct.toFixed(2).padStart(6)}%  ${r.name}`));
  fs.writeFileSync(`${OUT}/report.json`, JSON.stringify({ rows, problems }, null, 1));
  console.log(problems.length ? problems.map(x => '  ' + x).join('\n') : '0 problems'); process.exit(problems.length ? 1 : 0);
})();
