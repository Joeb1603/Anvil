// Zooms in, with the mouse wheel, at points all round our coasts and the edges of the square, and screenshots each,
// light and dark, so slivers and gaps along the coastlines can be seen.  node tests/ui/coast_zoom.js OUT POINTS.json
const { chromium } = require('playwright'); const fs = require('fs');
const [OUT, PTS] = process.argv.slice(2), PORT = process.env.PORT || 8767;
(async () => {
  const pts = JSON.parse(fs.readFileSync(PTS)); const b = await chromium.launch(); const shots = [];
  for (const scheme of ['light', 'dark']) {
    const p = await b.newPage({ viewport: { width: 1440, height: 900 }, colorScheme: scheme });
    await p.goto(`http://localhost:${PORT}/index.html`); await p.waitForTimeout(2000);
    await p.click('#nkey summary');  // fold the key out of the way
    for (let i = 0; i < pts.length; i++) {
      await p.click('#zreset'); await p.waitForTimeout(300);
      const at = () => p.evaluate(([x, y]) => { const s = document.getElementById('map');
        const pt = s.createSVGPoint(); pt.x = x; pt.y = y; const q = pt.matrixTransform(document.querySelector('.wsea').getScreenCTM()); return [q.x, q.y]; }, pts[i]);
      let [sx, sy] = await at();
      for (let k = 0; k < 5; k++) { await p.mouse.move(sx, sy); await p.mouse.wheel(0, -300); await p.waitForTimeout(200); [sx, sy] = await at(); }
      await p.mouse.move(1430, 890); await p.waitForTimeout(400);
      const f = `${OUT}/coast_${scheme}_${String(i).padStart(2, '0')}.png`;
      await p.screenshot({ path: f, clip: { x: 25, y: 106, width: 960, height: 640 } }); shots.push(f);
    }
    await p.close();
  }
  await b.close(); fs.writeFileSync(`${OUT}/report.json`, JSON.stringify({ shots: shots.length }));
  console.log(`${shots.length} coast close-ups in ${OUT}. Read every one.`);
})();
