// Pinches and drags the map on a phone with real touch events, on a CPU slowed four times (a mid-range phone).
//   cd map && python3 -m http.server 8767 &      then      node tests/ui/gestures.js OUTDIR [port]
// Fails if, while fingers are on the map,
//   - one frame in ten takes longer than 70 ms (the map stutters), or any frame takes longer than 400 ms;
//   - the browser redraws the map on every frame instead of sliding it as a picture (more than 15 paints a gesture; it was about 48 before, 6 now);
//   - on a touch screen, the baked picture of the map isn't made, doesn't cover the map, or doesn't move under the
//     fingers once the map has been still a moment, or the live map doesn't come back when they lift;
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
  await p.goto(`http://localhost:${PORT}/index.html`); await p.waitForLoadState('networkidle'); await p.waitForTimeout(1500);
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  const box = await p.locator('#map').boundingBox(), cx = box.x + box.width / 2, cy = box.y + box.height / 2;
  await p.evaluate(() => { window.__f = []; window.__down = 0;
    addEventListener('touchstart', () => { window.__down = 1; window.__labels = window.__atlas.labels(); }, true);
    addEventListener('touchend', () => { window.__down = 0; }, true);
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
  await cdp.send('Tracing.start', { categories: 'devtools.timeline', transferMode: 'ReportEvents' });
  await step('pinch_in', () => pinch(30, 150), zoomed(true));
  await step('pinch_in_again', () => pinch(30, 150), zoomed(true));
  await step('drag', () => drag(150, 75), moved);
  await step('drag_back', () => drag(-150, -75), moved);
  await step('two_finger_pan', twoFingerPan, (a, z) =>
    z.x - a.x < 60 || Math.abs(z.k / a.k - 1) > .01 ? "the map didn't follow the midpoint at the same zoom" : '');
  await step('pinch_out', () => pinch(150, 30), zoomed(false));
  await step('pinch_out_again', () => pinch(150, 30), zoomed(false));
  const traceDone = new Promise(r => cdp.once('Tracing.tracingComplete', r)); await cdp.send('Tracing.end'); await traceDone;
  const paints = traced.filter(e => e.name === 'Paint' && e.ph === 'X').length, GESTURES = 7;
  if (paints > GESTURES * 15) problems.push(`the map was redrawn ${paints} times in ${GESTURES} gestures: it should slide as a picture while fingers move it`);
  const fr = (await p.evaluate(() => window.__f)).slice(1).sort((a, c) => a - c), q = x => fr[Math.floor(x * (fr.length - 1))];
  const stats = { frames: fr.length, median: q(0.5), p90: q(0.9), worst: q(1), paints };
  if (stats.p90 > 70) problems.push(`stutters while fingers are on the map: one frame in ten takes ${stats.p90.toFixed(0)} ms`);
  if (stats.worst > 400) problems.push(`a frame took ${stats.worst.toFixed(0)} ms while fingers were on the map`);
  // On a touch screen, once the map has been still a moment, it is baked into a picture and fingers move that picture.
  // Wait for it, then drag and pinch: the picture must show (covering the whole map) while fingers are down, the live
  // map must come back when they lift, and the gestures must stay smooth.
  await p.locator('#zin').tap(); await p.locator('#zin').tap();  // zoomed in, where dragging moves the map
  const baked = () => p.evaluate(() => !!document.querySelector('.bake[data-ready]'));
  for (let t = 0; t < 80 && !(await baked()); t++) await p.waitForTimeout(100);
  if (!(await baked())) problems.push('no picture of the map was made after it was still for 8 seconds');
  else {
    const during = () => p.evaluate(() => { const w = document.querySelector('.bake'), m = document.querySelector('#map').getBoundingClientRect();
      const cs = [...w.querySelectorAll('canvas')].map(c => c.getBoundingClientRect());
      const covers = cs.some(r => r.left <= m.left + 1 && r.top <= m.top + 1 && r.right >= m.right - 1 && r.bottom >= m.bottom - 1);
      return { shown: w.classList.contains('on'), liveHidden: document.querySelector('#map').style.opacity === '0', covers }; });
    const after = () => p.evaluate(() => ({ shown: document.querySelector('.bake').classList.contains('on'), liveHidden: document.querySelector('#map').style.opacity === '0' }));
    await p.evaluate(() => { window.__f = []; });
    const bakedGesture = async (name, start, moves) => {
      await touch('touchStart', start); for (const m of moves.slice(0, -5)) await touch('touchMove', m);
      const d = await during(); const f = `${OUT}/gesture_${shots.length + 1}_${name}_mid.png`; await p.screenshot({ path: f }); shots.push(f);
      for (const m of moves.slice(-5)) await touch('touchMove', m);
      await touch('touchEnd', []); await p.waitForTimeout(800); const z = await after();
      if (!d.shown || !d.liveHidden) problems.push(`${name}: the picture of the map wasn't what moved under the fingers`);
      else if (!d.covers && !/pinch_out/.test(name)) /* pinching out shrinks the picture with the map */ problems.push(`${name}: the picture didn't cover the whole map mid-gesture (an empty edge)`);
      if (z.shown || z.liveHidden) problems.push(`${name}: the live map didn't come back when the fingers lifted`);
      const g = `${OUT}/gesture_${shots.length + 1}_${name}_after.png`; await p.screenshot({ path: g }); shots.push(g);
    };
    await bakedGesture('baked_drag', [[cx, cy]], Array.from({ length: 25 }, (_, i) => [[cx - 6 * (i + 1), cy + 3 * (i + 1)]]));
    // from one edge of the map to the other: the picture made at one edge must still cover the screen at the other
    await drag(400, 0); for (let t = 0; t < 30; t++) await p.waitForTimeout(100);
    for (let t = 0; t < 80 && !(await baked()); t++) await p.waitForTimeout(100); await p.waitForTimeout(2500);
    await bakedGesture('baked_long_drag', [[cx + 150, cy]], Array.from({ length: 25 }, (_, i) => [[cx + 150 - 24 * (i + 1), cy]]));
    // a drag only moves the map: the picture stays usable (it was once thrown away by the drag itself)
    if (!(await baked())) problems.push('baked_drag: the picture was thrown away by a plain drag');
    for (let t = 0; t < 80 && !(await baked()); t++) await p.waitForTimeout(100);
    await p.waitForTimeout(2500);  // a picture for the new view
    await bakedGesture('baked_pinch_out', [[cx - 120, cy], [cx + 120, cy]], Array.from({ length: 25 }, (_, i) => [[cx - 120 + 3.6 * (i + 1), cy], [cx + 120 - 3.6 * (i + 1), cy]]));
    const bf = (await p.evaluate(() => window.__f)).slice(1).sort((a, c) => a - c), bq = x => bf[Math.floor(x * (bf.length - 1))];
    stats.baked = { frames: bf.length, median: bq(0.5), p90: bq(0.9), worst: bq(1) };
    if (stats.baked.p90 > 50) problems.push(`stutters while moving the picture of the map: one frame in ten takes ${stats.baked.p90.toFixed(0)} ms`);
  }
  // Right after the map changes there's no picture yet: the phone must redraw the map as it moves, not slide the live
  // map (Safari draws only part of a moved live map, and the rest stays blank until the finger lifts).
  await p.locator('#prev').tap(); await p.waitForTimeout(300);
  await touch('touchStart', [[cx, cy]]); for (let i = 1; i <= 10; i++) await touch('touchMove', [[cx - 8 * i, cy + 4 * i]]);
  if (await p.evaluate(() => document.querySelector('#map').style.transform)) problems.push('with no picture ready, the phone slid the live map instead of redrawing it');
  await touch('touchEnd', []);
  // and a quick flick, lifted before the next frame, must still leave the map where the finger did
  await touch('touchStart', [[cx, cy]]); await touch('touchMove', [[cx + 40, cy + 30]]); await touch('touchEnd', []); await p.waitForTimeout(300);
  if (await p.evaluate(() => { const st = window.__atlas.st; return document.querySelector('#map .natline').parentNode.getAttribute('transform') !== `translate(${st.x} ${st.y}) scale(${st.k})`; }))
    problems.push('a quick drag with no picture ready left the map short of where the finger stopped');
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
  if (stats.baked) console.log(`moving the baked picture: ${stats.baked.frames} frames, median ${stats.baked.median.toFixed(0)} ms, p90 ${stats.baked.p90.toFixed(0)} ms, worst ${stats.baked.worst.toFixed(0)} ms`);
  console.log(problems.length ? problems.map(x => '  ' + x).join('\n') : '0 problems');
  console.log(`${shots.length} screenshots in ${OUT}. Now read every one.`);
  await b.close(); process.exit(problems.length ? 1 : 0);
})();
