// Pinches and drags the map on a phone with real touch events, on a CPU slowed four times (a mid-range phone).
//   cd map && python3 -m http.server 8767 &      then      node tests/ui/gestures.js OUTDIR [port]
// Fails if, while fingers are on the map,
//   - one frame in ten takes longer than 70 ms (the map stutters), or any frame takes longer than 400 ms;
//   - the browser redraws the map on every frame instead of sliding it as a picture (more than 4 page repaints a gesture while they're down; it was about 48, and is 1 or 2 now);
//   - the phone's own drawing of the map (its canvases) isn't what shows, doesn't move with the fingers or leaves an empty edge;
//   - a finger that lands about a second after the last gesture waits over 800 ms for the page to notice it (it was up
//     to 2,200 ms when the browser drew the map again after every gesture);
// or if, after the fingers lift,
//   - the map didn't zoom or move as the fingers did;
//   - names disappear, fail to reflow after a zoom, or unnecessarily reflow after a pure pan.
// Saves a screenshot after each gesture (OUTDIR/gesture_*.png) and OUTDIR/report.json.
const { chromium, devices } = require('playwright');
const fs = require('fs');
const OUT = process.argv[2] || 'gestures', PORT = process.argv[3] || 8767;
fs.mkdirSync(OUT, { recursive: true });
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ ...devices['iPhone 13'] });
  const p = await ctx.newPage(), errors = [];
  p.on('pageerror', e => errors.push(e.message));
  const cdp = await ctx.newCDPSession(p);
  await p.goto(`http://localhost:${PORT}/index.html`); await p.waitForLoadState('networkidle', { timeout: 6000 }).catch(() => {}); await p.waitForTimeout(1500);
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  const box = await p.locator('#map').boundingBox(), cx = box.x + box.width / 2, cy = box.y + box.height / 2;
  await p.evaluate(() => { window.__f = []; window.__down = 0;
    addEventListener('touchstart', () => { window.__down = 1; performance.mark('finger-down'); window.__labels = window.__atlas.labels(); }, true);
    addEventListener('touchend', () => { window.__down = 0; performance.mark('finger-up'); }, true);
    let t = performance.now(); const f = n => { if (window.__down) window.__f.push(n - t); t = n; requestAnimationFrame(f); }; requestAnimationFrame(f); });
  const view = () => p.evaluate(() => { const g = document.querySelector('#map .natline').parentNode, m = g.getScreenCTM();
    const names = [...document.querySelectorAll('#map text')].filter(e => getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 0);
    return { k: m.a, x: m.e, y: m.f, names: names.length, redrawn: window.__labels !== window.__atlas.labels(), labelZoom: window.__atlas.labels().k, zoom: window.__atlas.st.k }; });
  const touch = (type, pts) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: pts.map(([x, y], id) => ({ x, y, id })) });
  const pinch = async (d0, d1) => { await touch('touchStart', [[cx - d0, cy], [cx + d0, cy]]);
    for (let i = 1; i <= 25; i++) { const d = d0 + (d1 - d0) * i / 25; await touch('touchMove', [[cx - d, cy], [cx + d, cy]]); }
    await touch('touchEnd', []); };
  const twoFingerPan = async () => {
    const points = x => [[x - 30, cy], [x + 30, cy]];
    await touch('touchStart', points(cx));
    for (let i = 1; i <= 25; i++) await touch('touchMove', points(cx + 3 * i));
    await touch('touchEnd', []);
  };
  const drag = async (dx, dy) => { await touch('touchStart', [[cx, cy]]);
    for (let i = 1; i <= 25; i++) await touch('touchMove', [[cx + dx * i / 25, cy + dy * i / 25]]); await touch('touchEnd', []); };
  const problems = [], shots = [];
  const step = async (name, act, expect) => {
    const a = await view(); await act(); await p.waitForTimeout(1000); const z = await view();
    const why = expect(a, z); if (why) problems.push(`${name}: ${why}`);
    if (!z.names) problems.push(`${name}: no names showing a second after the fingers lifted`);
    if (z.labelZoom !== z.zoom) problems.push(`${name}: stale label zoom`);
    if (a.zoom === z.zoom && z.redrawn) problems.push(`${name}: labels rebuilt during a pure pan`);
    const f = `${OUT}/gesture_${shots.length + 1}_${name}.png`; await p.screenshot({ path: f }); shots.push(f); };
  const zoomed = more => (a, z) => (more ? z.k > a.k * 1.5 : z.k < a.k / 1.5) ? '' : `zoom went from ${a.k.toFixed(2)} to ${z.k.toFixed(2)}`;
  const moved = (a, z) => Math.hypot(z.x - a.x, z.y - a.y) > 60 ? '' : 'the map didn\'t follow the finger';
  // Count the browser's paints of the page while gestures run: the map should slide as a picture while fingers are
  // on it and be drawn once when they lift, not on every frame (that redrawing is what stutters on a real phone).
  const traced = []; cdp.on('Tracing.dataCollected', d => traced.push(...d.value));
  await cdp.send('Tracing.start', { categories: 'devtools.timeline,blink.user_timing', transferMode: 'ReportEvents' });
  await step('pinch_in', () => pinch(30, 150), zoomed(true));
  await step('pinch_in_again', () => pinch(30, 150), zoomed(true));
  await step('drag', () => drag(150, 75), moved);
  await step('drag_back', () => drag(-150, -75), moved);
  await step('two_finger_pan', twoFingerPan, (a, z) =>
    z.x - a.x < 60 || Math.abs(z.k / a.k - 1) > .01 ? "the map didn't follow the midpoint at the same zoom" : '');
  await step('pinch_out', () => pinch(150, 30), zoomed(false));
  await step('pinch_out_again', () => pinch(150, 30), zoomed(false));
  const traceDone = new Promise(r => cdp.once('Tracing.tracingComplete', r)); await cdp.send('Tracing.end'); await traceDone;
  // (a canvas is listed as painted whenever the page is, at no cost, so only the page itself counts)
  const GESTURES = 7; let paints = 0, down = false;
  for (const e of traced.sort((a, c) => a.ts - c.ts)) { if (e.name === 'finger-down') down = true; else if (e.name === 'finger-up') down = false;
    else if (down && e.name === 'Paint' && e.ph === 'X' && e.args.data?.nodeName !== 'CANVAS') paints++; }
  if (paints > GESTURES * 4) problems.push(`the map was redrawn ${paints} times in ${GESTURES} gestures: it should slide as a picture while fingers move it`);
  const fr = (await p.evaluate(() => window.__f)).slice(1).sort((a, c) => a - c), q = x => fr[Math.floor(x * (fr.length - 1))];
  const stats = { frames: fr.length, median: q(0.5), p90: q(0.9), worst: q(1), paints };
  if (stats.p90 > 70) problems.push(`stutters while fingers are on the map: one frame in ten takes ${stats.p90.toFixed(0)} ms`);
  if (stats.worst > 400) problems.push(`a frame took ${stats.worst.toFixed(0)} ms while fingers were on the map`);
  // A phone shows its own drawing of the map, on canvases that slide with the fingers. The live map under them stays
  // see-through throughout, and only takes the taps.
  await p.locator('#zin').tap(); await p.locator('#zin').tap();  // zoomed in, where dragging moves the map
  const drawn = async why => { try { await p.waitForFunction(() => document.querySelector('.bake[data-ready]'), null, { timeout: 15000 }); } catch (e) { problems.push(`${why}: the phone never finished drawing the map`); } };
  const look = () => p.evaluate(() => { const m = document.querySelector('#map').getBoundingClientRect(), { painter, st } = window.__atlas;
    const covers = c => { if (!c) return false; const r = c.getBoundingClientRect(); return r.left <= m.left + 1 && r.top <= m.top + 1 && r.right >= m.right - 1 && r.bottom >= m.bottom - 1; };
    return { on: painter.on, error: painter.error && painter.error.message, seeThrough: getComputedStyle(document.querySelector('#map')).opacity === '0', sharp: covers(painter.front), covers: covers(painter.front) || covers(painter.under),
      at: painter.front && painter.front.getBoundingClientRect().left, live: document.querySelector('#map .natline').parentNode.getAttribute('transform') === `translate(${st.x} ${st.y}) scale(${st.k})` }; });
  await p.evaluate(() => { window.__f = []; });
  const watched = async (name, start, moves, wait = true) => {
    if (wait) await drawn(name); const a = await look();
    await touch('touchStart', start); for (const m of moves.slice(0, -5)) await touch('touchMove', m);
    await p.evaluate(() => new Promise(f => requestAnimationFrame(() => requestAnimationFrame(f)))); const d = await look();
    let f = `${OUT}/gesture_${shots.length + 1}_${name}_mid.png`; await p.screenshot({ path: f }); shots.push(f);
    for (const m of moves.slice(-5)) await touch('touchMove', m);
    await touch('touchEnd', []); await drawn(name); await p.waitForTimeout(300); const z = await look();
    if (!d.on || !d.seeThrough || Math.abs(d.at - a.at) < 5) problems.push(`${name}: the phone's drawing of the map wasn't what moved under the fingers ${d.error || ''}`);
    else if (!d.covers && !/pinch_out/.test(name)) /* pinching out shrinks it with the map */ problems.push(`${name}: the drawing didn't cover the whole map mid-gesture (an empty edge)`);
    if (!z.sharp || !z.seeThrough) problems.push(`${name}: no sharp drawing of the whole view after the fingers lifted`);
    if (!z.live) problems.push(`${name}: the live map, which takes the taps, isn't where the drawing is`);
    f = `${OUT}/gesture_${shots.length + 1}_${name}_after.png`; await p.screenshot({ path: f }); shots.push(f);
  };
  const across = (x0, dx, dy = 0) => Array.from({ length: 25 }, (_, i) => [[x0 + dx * (i + 1), cy + dy * (i + 1)]]);
  await watched('canvas_drag', [[cx, cy]], across(cx, -6, 3));
  // from one edge of the map to the other, further than the sharp drawing reaches
  await drag(400, 0); await p.waitForTimeout(500); await watched('canvas_long_drag', [[cx + 150, cy]], across(cx + 150, -24));
  await watched('canvas_pinch_out', [[cx - 120, cy], [cx + 120, cy]], Array.from({ length: 25 }, (_, i) => [[cx - 120 + 3.6 * (i + 1), cy], [cx + 120 - 3.6 * (i + 1), cy]]));
  // straight after the map changes, before the new drawing is ready, the old one must still move and cover the map
  await p.locator('#zin').tap(); await p.locator('#zin').tap(); await p.waitForTimeout(600);
  await p.locator('#prev').tap(); await watched('canvas_season_drag', [[cx, cy]], across(cx, 6, 3), false);
  { const bf = (await p.evaluate(() => window.__f)).slice(1).sort((a, c) => a - c), bq = x => bf[Math.floor(x * (bf.length - 1))];
    stats.canvas = { frames: bf.length, median: bq(0.5), p90: bq(0.9), worst: bq(1) };
    if (stats.canvas.p90 > 50) problems.push(`stutters while moving the phone's drawing: one frame in ten takes ${stats.canvas.p90.toFixed(0)} ms`); }
  // a quick flick, lifted before the next frame, must still leave the map where the finger did
  await touch('touchStart', [[cx, cy]]); await touch('touchMove', [[cx + 40, cy + 30]]); await touch('touchEnd', []); await p.waitForTimeout(300);
  if (!(await look()).live) problems.push('a quick flick left the map short of where the finger stopped');
  // Gestures about a second apart, when the map used to be busy drawing itself: how long until the page notices each finger?
  await p.evaluate(() => { window.__waits = []; addEventListener('touchstart', e => window.__waits.push(performance.now() - e.timeStamp), true); });
  for (const [i, gap] of [500, 800, 1100, 1600, 700, 1300].entries()) { if (i % 3 === 0) await pinch(i ? 120 : 40, i ? 60 : 110); else await drag(i % 2 ? 120 : -120, 40); await p.waitForTimeout(gap); }
  stats.waits = (await p.evaluate(() => window.__waits)).map(Math.round);
  if (Math.max(...stats.waits) > 800) problems.push(`a finger waited ${Math.max(...stats.waits)} ms for the map to respond`);
  await p.locator('#next').tap(); await p.waitForTimeout(300);
  await p.locator('#zreset').tap(); await p.waitForTimeout(800);
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 1 });
  // A long drag made of small movements should keep the selected place, just like a fast drag.
  await p.locator('#zin').tap();
  const land = await p.evaluate(() => {
    const box = document.querySelector('#map').getBoundingClientRect();
    for (let y = box.top + 120; y < box.bottom - 110; y += 10) {
      for (let x = box.left + 60; x < box.right - 90; x += 10) {
        if (document.elementFromPoint(x, y)?.matches('.cell') &&
            document.elementFromPoint(x + 30, y) === document.elementFromPoint(x, y)) return { x, y };
      }
    }
    throw new Error('No visible land for slow drag');
  });
  const seasonTitle = await p.locator('#htitle').textContent();
  await p.mouse.click(land.x, land.y);
  const title = await p.locator('#htitle').textContent();
  if (title === seasonTitle) problems.push('could not select a place for the slow drag');
  await p.mouse.move(land.x, land.y);
  await p.mouse.down();
  await p.mouse.move(land.x + 30, land.y, { steps: 30 });
  await p.mouse.up();
  if (await p.locator('#htitle').textContent() !== title) problems.push('slow drag changed the selected place');
  // iOS requires focus in the tap's click handler to open its keyboard.
  await p.evaluate(() => window.addEventListener('click', () => { window.searchFocused = document.activeElement.id === 'q'; }, { once: true }));
  await p.locator('#ph-search').tap();
  if (!await p.evaluate(() => window.searchFocused)) problems.push('search did not focus in the tap');
  if (errors.length) problems.push(`page errors: ${errors.slice(0, 3).join(' | ')}`);
  fs.writeFileSync(`${OUT}/report.json`, JSON.stringify({ stats, problems, shots }, null, 1));
  console.log(`frames while touching: ${stats.frames}, median ${stats.median.toFixed(0)} ms, p90 ${stats.p90.toFixed(0)} ms, worst ${stats.worst.toFixed(0)} ms; ${stats.paints} paints in 7 gestures`);
  console.log(`moving the phone's drawing: ${stats.canvas.frames} frames, median ${stats.canvas.median.toFixed(0)} ms, p90 ${stats.canvas.p90.toFixed(0)} ms, worst ${stats.canvas.worst.toFixed(0)} ms; fingers waited ${stats.waits.join(', ')} ms`);
  console.log(problems.length ? problems.map(x => '  ' + x).join('\n') : '0 problems');
  console.log(`${shots.length} screenshots in ${OUT}. Now read every one.`);
  await b.close(); process.exit(problems.length ? 1 : 0);
})();
