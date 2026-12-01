// Follows every link in the place cards and checks what happens, on a desktop and a phone screen.
//   cd map && python3 -m http.server 8767 &      then      node tests/ui/card_links.js [port]
// For each territory and nation card: every visible place link is clicked, and the check fails if
//   - the card that opens isn't the place clicked (a town opens its own card, outlining its region), or nothing is outlined;
//   - the outlined place isn't inside the visible part of the map (not under the card, the sheet or an edge),
//     isn't roughly centred there, or is too small to see;
//   - the card's Back button doesn't return to the card before.
const { chromium, devices } = require('playwright');
const PORT = process.argv[2] || 8767;
const SCREENS = [['desktop 1440', { viewport: { width: 1440, height: 900 } }], ['iPhone 13', { ...devices['iPhone 13'] }]];

function check(expect) {  // runs in the page: where the outlined target sits relative to the visible map
  const pk = document.getElementById('peek'), h3 = pk.querySelector('h3'), line = document.querySelector('.peekline');
  const svg = document.getElementById('map').getBoundingClientRect(), card = pk.getBoundingClientRect();
  const sheet = document.getElementById('panel').getBoundingClientRect();
  let L = svg.left, R = svg.right, T = svg.top, B = svg.bottom;
  if (card.width < svg.width * 0.7) R = Math.min(R, card.left); else T = Math.max(T, card.bottom);
  if (sheet.top > svg.top && sheet.top < B && sheet.left < svg.left + 10) B = Math.min(B, sheet.top);
  const o = line.getBoundingClientRect(), problems = [];
  const same = (a, b) => a.replace(/[’‘]/g, "'") === b.replace(/[’‘]/g, "'");
  if (!h3 || !same(h3.textContent, expect)) problems.push(`card shows "${h3 && h3.textContent}"`);
  if (!line.getAttribute('d')) problems.push('nothing outlined');
  else {
    const iw = Math.max(0, Math.min(o.right, R) - Math.max(o.left, L)), ih = Math.max(0, Math.min(o.bottom, B) - Math.max(o.top, T));
    const inside = (iw * ih) / Math.max(1, o.width * o.height);
    const off = Math.max(Math.abs((o.left + o.right) / 2 - (L + R) / 2) / (R - L), Math.abs((o.top + o.bottom) / 2 - (T + B) / 2) / (B - T));
    if (inside < 0.85) problems.push(`only ${Math.round(inside * 100)}% on the visible map`);
    if (off > 0.25) problems.push(`off-centre by ${Math.round(off * 100)}% of the visible map`);
    if (Math.max(o.width, o.height) < 40) problems.push(`tiny (${Math.round(Math.max(o.width, o.height))}px)`);
  }
  return problems;
}

(async () => {
  const b = await chromium.launch(); let failures = 0, checks = 0;
  for (const [name, opts] of SCREENS) {
    const p = await b.newPage({ ...opts, reducedMotion: 'reduce' }); const errs = [];
    p.on('pageerror', e => errs.push(e.message));
    await p.goto(`http://localhost:${PORT}/index.html`); await p.waitForLoadState('networkidle');
    const starts = await p.evaluate(() => [
      ...window.__ATLAS__.territories.filter(t => !t.sea).map(t => ({ kind: 't', name: t.name, t: t.name })),
      ...window.__ATLAS__.holders.filter(h => h.group === 'Imperial nations' && h.id !== 'The Empire').map(h => ({ kind: 'n', name: h.id }))]);
    const bad = [];
    for (const start of starts) {
      await p.evaluate(t => { window.__atlas.closePeek(); window.__atlas.view(1, 0, 0); window.__atlas.peek(t); }, start); await p.waitForTimeout(80);
      const label = start.name;
      let pr = await p.evaluate(check, label); checks++;
      if (pr.length) { await p.waitForTimeout(700); pr = await p.evaluate(check, label); }
      if (pr.length) bad.push(`${label} (opened directly): ${pr.join('; ')}`);
      const links = await p.evaluate(() => [...new Set([...document.querySelectorAll('#peek .plink')].filter(x => x.offsetParent).map(x => x.textContent))]);
      for (const text of links.filter(t => t !== label)) {
        // a town's link opens the town's own card, which outlines its region and says where it is
        const town = await p.evaluate(t => { const x = [...document.querySelectorAll('#peek .plink')].find(y => y.offsetParent && y.textContent === t); if (!x) return null;
          const m = /^.+, in (.+)$/.exec(x.title || ''); x.click(); return m ? m[1] : ''; }, text);
        if (town === null) continue; await p.waitForTimeout(80);
        pr = await p.evaluate(check, text); checks++;
        if (pr.length) { await p.waitForTimeout(700); pr = await p.evaluate(check, text); }  // the map may still be moving: a real problem stays
        if (town) { checks++; const sub = await p.evaluate(() => (document.querySelector('#peek .sub') || {}).textContent || '');
          if (!sub.includes(' in ' + town)) pr.push(`town card doesn't say it's in ${town} ("${sub}")`); }
        if (pr.length) bad.push(`${label} → ${text}: ${pr.join('; ')}`);
        const back = await p.evaluate(() => { const x = document.querySelector('#peek .pback'); if (x) x.click(); return !!x; }); await p.waitForTimeout(60);
        const now = await p.evaluate(() => document.querySelector('#peek h3').textContent);
        checks++; if (!back || now.replace(/[’‘]/g, "'") !== label.replace(/[’‘]/g, "'")) bad.push(`${label} → ${text}: Back went to "${now}"`);
      }
    }
    failures += bad.length;
    console.log(`\n${name}: ${bad.length} problems` + (errs.length ? `, page errors: ${errs.slice(0, 3).join(' | ')}` : ''));
    const by = {}; for (const x of bad) { const k = x.replace(/^.*?: /, '').replace(/\d+/g, 'N'); (by[k] = by[k] || []).push(x); }
    for (const [k, v] of Object.entries(by).sort((a, c) => c[1].length - a[1].length)) console.log(`  ${v.length} × ${k}   e.g. ${v.slice(0, 3).join(' / ')}`);
    await p.close();
  }
  console.log(`\n${checks} checks, ${failures} problems`);
  await b.close(); process.exit(failures ? 1 : 0);
})();
