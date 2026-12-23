// Follows every link in the place cards and checks what happens, on a desktop and a phone screen.
//   cd map && python3 -m http.server 8767 &      then      node tests/ui/card_links.js [port] [part, e.g. 1/4]
// The whole run is about 17,000 checks. A part does its share of the starting cards on both screens, so the parts can
// run at the same time (1/4, 2/4, 3/4 and 4/4 together check exactly what a run without a part does).
// For each territory and nation card: every visible place link is clicked, and the check fails if
//   - the card that opens isn't the place clicked (a town opens its own card, outlining its region), or nothing is outlined;
//   - the outlined place isn't inside the visible part of the map (not under the card, the sheet or an edge),
//     isn't roughly centred there, or is too small to see;
//   - the card's Back button doesn't return to the card before.
const { chromium, devices } = require('playwright');
const PORT = process.argv[2] || 8767, [PART, PARTS] = (process.argv[3] || '1/1').split('/').map(Number);
if (!(PART >= 1 && PART <= PARTS)) { console.error(`"${process.argv[3]}" isn't a part: write 1/4, 2/4 and so on`); process.exit(2); }
const SCREENS = [['desktop 1440', { viewport: { width: 1440, height: 900 } }], ['iPhone 13', { ...devices['iPhone 13'] }]];

function check(expect) {  // runs in the page: where the outlined target sits relative to the visible map
  const pk = document.getElementById('peek'), h3 = pk.querySelector('h3'), line = document.querySelector('.peekline');
  const svg = document.getElementById('map').getBoundingClientRect(), card = pk.getBoundingClientRect();
  const sheet = document.getElementById('panel').getBoundingClientRect();
  let L = svg.left, R = svg.right, T = svg.top, B = svg.bottom;
  if (card.width < svg.width * 0.7) R = Math.min(R, card.left); else T = Math.max(T, card.bottom);
  if (sheet.top > svg.top && sheet.top < B && sheet.left < svg.left + 10) B = Math.min(B, sheet.top);
  const o = line.getBoundingClientRect(), problems = [];
  const plain = x => x.replace(/[’‘]/g, "'").replace(/^the /, 'The '), same = (a, b) => plain(a) === plain(b);  // (a link in a sentence says "the Rushes")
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

// Events are built on the first toggle. Wait for the advertised preview and for the first season
// download to populate Read more. All the starting cards use the same season.
async function openEvents(page) {
  const summary = page.locator('#peek > details > summary').filter({ hasText: /^Events / });
  if (!(await summary.count())) {  // a card with no events says so in a line instead of a fold
    if (!(await page.locator('#peek > .empty').filter({ hasText: /^No events / }).count())) throw new Error('the card neither lists events nor says there are none');
    return;
  }
  const count = Math.min(40, Number(/(\d+)( on its lands, (\d+) elsewhere)?\)$/.exec(await summary.innerText()).slice(1).filter(x => /^\d+$/.test(x)).reduce((a, x) => a + +x, 0)));
  await summary.click();
  await page.waitForFunction(n => {
    const fold = [...document.querySelectorAll('#peek > details[open]')].find(d => d.querySelector('summary').textContent.startsWith('Events '));
    return fold && fold.querySelectorAll('.ev').length === n && (n ? fold.querySelector('.ev .more') : fold.querySelector('.empty'));
  }, count);
}

// Back rebuilds the card, so expand its supporting text again before looking up each link.
// Chromium can give elements in closed details an offsetParent even though they are hidden.
function cardLinks(text) {
  const card = document.querySelector('#peek');
  const more = card.querySelector('.psum p:not([hidden]) .moreov');
  if (more?.textContent === 'More') more.click();
  for (const s of card.querySelectorAll('details:not([open]) > summary')) s.click();
  const links = [...card.querySelectorAll('.plink')].filter(x =>
    !x.closest('[hidden], details:not([open])') && x.checkVisibility({ visibilityProperty: true }));
  if (text === undefined) return {
    names: [...new Set(links.map(x => x.textContent))],
    events: links.filter(x => x.closest('.ev')).length
  };
  const link = links.find(x => x.textContent === text);
  if (!link) return null;
  link.scrollIntoView({ block: 'center', behavior: 'instant' });
  const r = link.getBoundingClientRect();
  if (!link.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2))) return null;
  const town = /^.+, in (.+)$/.exec(link.title || '');
  link.click();
  return town ? town[1] : '';
}

(async () => {
  const b = await chromium.launch(); let failures = 0, checks = 0;
  for (const [name, opts] of SCREENS) {
    const p = await b.newPage({ ...opts, reducedMotion: 'reduce' }); const errs = [];
    p.on('pageerror', e => errs.push(e.message));
    await p.goto(`http://localhost:${PORT}/index.html`); await p.waitForLoadState('networkidle', { timeout: 6000 }).catch(() => {});
    // With reduced motion the camera settles on its next frame, even on a busy runner.
    const cameraFrame = () => p.evaluate(() => new Promise(resolve => requestAnimationFrame(resolve)));
    const starts = (await p.evaluate(() => [
      ...window.__ATLAS__.territories.filter(t => !t.sea).map(t => ({ kind: 't', name: t.name, t: t.name })),
      ...window.__ATLAS__.holders.filter(h => h.group === 'Imperial nations' && h.id !== 'The Empire').map(h => ({ kind: 'n', name: h.id }))]))
      .filter((_, i) => i % PARTS === PART - 1);
    const bad = []; let eventLinks = 0;
    for (const start of starts) {
      await p.evaluate(t => { window.__atlas.closePeek(); window.__atlas.view(1, 0, 0); window.__atlas.peek(t); }, start); await cameraFrame();
      const label = start.name;
      let pr = await p.evaluate(check, label); checks++;
      if (pr.length) { await p.waitForTimeout(700); pr = await p.evaluate(check, label); }
      if (pr.length) bad.push(`${label} (opened directly): ${pr.join('; ')}`);
      await openEvents(p);
      const { names, events } = await p.evaluate(cardLinks);
      eventLinks += events;
      if (names.includes(label)) bad.push(`${label}: the card links to itself`);
      for (const text of names.filter(t => t !== label)) {
        const town = await p.evaluate(cardLinks, text);
        if (town === null) { bad.push(`${label} → ${text}: link missing or obscured`); continue; }
        await cameraFrame();
        pr = await p.evaluate(check, text); checks++;
        if (pr.length) { await p.waitForTimeout(700); pr = await p.evaluate(check, text); }  // the map may still be moving: a real problem stays
        if (town) { checks++; const sub = await p.evaluate(() => (document.querySelector('#peek .sub') || {}).textContent || '');
          if (!sub.includes(' in ' + town)) pr.push(`town card doesn't say it's in ${town} ("${sub}")`); }
        if (pr.length) bad.push(`${label} → ${text}: ${pr.join('; ')}`);
        const back = await p.evaluate(() => { const x = document.querySelector('#peek .pback'); if (x) x.click(); return !!x; }); await cameraFrame();
        const now = await p.evaluate(() => document.querySelector('#peek h3').textContent);
        checks++; if (!back || now.replace(/[’‘]/g, "'") !== label.replace(/[’‘]/g, "'")) bad.push(`${label} → ${text}: Back went to "${now}"`);
      }
    }
    if (!eventLinks) bad.push('No links found in Events');
    failures += bad.length + errs.length;
    console.log(`\n${name}: ${eventLinks} event links, ${bad.length} problems` + (errs.length ? `, page errors: ${errs.slice(0, 3).join(' | ')}` : ''));
    const by = {}; for (const x of bad) { const k = x.replace(/^.*?: /, '').replace(/\d+/g, 'N'); (by[k] = by[k] || []).push(x); }
    for (const [k, v] of Object.entries(by).sort((a, c) => c[1].length - a[1].length)) console.log(`  ${v.length} × ${k}   e.g. ${v.slice(0, 3).join(' / ')}`);
    await p.close();
  }
  console.log(`\n${PARTS > 1 ? `part ${PART} of ${PARTS}: ` : ''}${checks} checks, ${failures} problems`);
  await b.close(); process.exit(failures ? 1 : 0);
})();
