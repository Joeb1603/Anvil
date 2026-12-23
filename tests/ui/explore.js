// A wandering session: realistic actions in a random (seeded) order, on a phone and a desktop, the way someone
// uses the atlas for a while with no particular aim. After every action it saves a screenshot (to look at, one
// by one) and checks what any user would notice:
//   page errors; the page scrolling sideways; text cut off or overlapping in the panel, card or header;
//   controls too small to tap (phone); the card or panel naming something other than what was picked;
//   the picked place not visible on the map.
//   cd map && python3 -m http.server 8767 &      then      node tests/ui/explore.js <outdir> [steps] [seed]
const { chromium, devices } = require('playwright');
const fs = require('fs');
const OUT = process.argv[2] || 'explore-out', STEPS = +(process.argv[3] || 40), SEED = +(process.argv[4] || 7), PORT = process.env.PORT || 8767;
fs.mkdirSync(OUT, { recursive: true });
let seed = SEED; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const pick = a => a[Math.floor(rnd() * a.length)];

function invariants(phone) {  // runs in the page
  const out = [], vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    if (!(r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && e.closest('[hidden]') === null)) return false;
    // a closed fold keeps its contents laid out but unseen (Chromium), so they count as hidden
    for (let d = e.closest('details:not([open])'); d; d = d.parentElement && d.parentElement.closest('details:not([open])')) if (!e.closest('summary') || e.closest('summary').parentElement !== d) return false;
    for (let a = e.parentElement; a; a = a.parentElement) { const o = getComputedStyle(a).overflowY;  // scrolled out of view inside a panel
      if (o === 'auto' || o === 'scroll' || o === 'hidden') { const c = a.getBoundingClientRect(); if (r.bottom < c.top + 2 || r.top > c.bottom - 2) return false; } }
    return true; };
  if (document.documentElement.scrollWidth > innerWidth + 1) out.push(`page scrolls sideways (${document.documentElement.scrollWidth}px)`);
  // event counts drawn over one another ("1" on "16" reads as "1 6")
  const M = [...document.querySelectorAll('#map .mark')].filter(e => e.style.display !== 'none').map(e => { const r = e.querySelector('circle:not(.hit)').getBoundingClientRect(); return { n: e.querySelector('text').textContent, x: r.left + r.width / 2, y: r.top + r.height / 2, r: r.width / 2 }; });
  M.forEach((a, i) => M.slice(i + 1).forEach(c => { if (Math.hypot(a.x - c.x, a.y - c.y) < a.r + c.r - 1.5) out.push(`event counts ${a.n} and ${c.n} overlap`); }));
  // text cut off: elements in the UI whose content is wider than they are (ellipsis on purpose excepted)
  for (const e of document.querySelectorAll('#pbody *, #peek *, .top *, .rail *, .tabs button, #htitle')) {
    if (!vis(e) || !e.childElementCount && !e.textContent.trim()) continue;
    const s = getComputedStyle(e); if (s.textOverflow === 'ellipsis' || s.overflowX === 'auto' || s.overflowX === 'scroll') continue;
    if (e.scrollWidth > e.clientWidth + 2 && s.overflowX === 'hidden') out.push(`cut off: "${e.textContent.trim().slice(0, 40)}"`);
  }
  // overlapping controls: buttons/links/inputs in the chrome (not the map) that overlap each other
  // (inline links in running text are left out: one that wraps onto two lines has a box spanning both)
  const ctl = [...document.querySelectorAll('.top button, .top input, .rail button, .rail input, .zoom button, #ph-key, .tabs button, #handle, #peek button, #peek a, #pbody button.back, #pbody .crumb button, #pbody .crumb a')]
    .filter(e => vis(e) && !e.classList.contains('plink') && !e.closest('p, .src'));
  for (let i = 0; i < ctl.length; i++) for (let j = i + 1; j < ctl.length; j++) {
    // a control's box, cut to what its scrolling container shows (a button scrolled half out of a card isn't over the sheet)
    const shown = e => { const r = e.getBoundingClientRect(); let L = r.left, T = r.top, R = r.right, B = r.bottom;
      for (let a = e.parentElement; a; a = a.parentElement) { const o = getComputedStyle(a).overflowY; if (o === 'auto' || o === 'scroll' || o === 'hidden') {
        const c = a.getBoundingClientRect(); L = Math.max(L, c.left); T = Math.max(T, c.top); R = Math.min(R, c.right); B = Math.min(B, c.bottom); } }
      return { left: L, top: T, right: R, bottom: B }; };
    const a = shown(ctl[i]), b = shown(ctl[j]);
    if (ctl[i].contains(ctl[j]) || ctl[j].contains(ctl[i])) continue;
    const mapCtl = e => e.closest('.zoom') || e.id === 'ph-key';  // the open info panel covers the map's own buttons on purpose
    if ((mapCtl(ctl[i]) && ctl[j].closest('#panel')) || (mapCtl(ctl[j]) && ctl[i].closest('#panel'))) continue;
    let w = Math.min(a.right, b.right) - Math.max(a.left, b.left), h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    // a link that wraps onto two lines has a box spanning both: compare its lines one by one
    if (w > 3 && h > 3 && (ctl[i].getClientRects().length > 1 || ctl[j].getClientRects().length > 1)) {
      const hit = [...ctl[i].getClientRects()].some(x => [...ctl[j].getClientRects()].some(y =>
        Math.min(x.right, y.right) - Math.max(x.left, y.left) > 3 && Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top) > 3));
      if (!hit) { w = 0; h = 0; } }
    if (w > 3 && h > 3) {
      // a control covered by the card or sheet is fine if it's under it, not on top
      const top = document.elementFromPoint((Math.max(a.left, b.left) + Math.min(a.right, b.right)) / 2, (Math.max(a.top, b.top) + Math.min(a.bottom, b.bottom)) / 2);
      if (top && (ctl[i].contains(top) || ctl[j].contains(top))) out.push(`controls overlap: "${(ctl[i].textContent || ctl[i].ariaLabel || ctl[i].id).trim().slice(0, 20)}" / "${(ctl[j].textContent || ctl[j].ariaLabel || ctl[j].id).trim().slice(0, 20)}"`);
    }
  }
  // tap targets on phones (inline text links excepted)
  if (phone) for (const e of document.querySelectorAll('button, input, [role="button"], a')) {
    if (!vis(e) || e.closest('p') || e.classList.contains('plink') || e.closest('#map')) continue;
    const r = e.getBoundingClientRect(); const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (!top || !e.contains(top) && top !== e) continue;  // hidden under something
    if (Math.max(r.width, r.height) < 32 && Math.min(r.width, r.height) < 24) out.push(`small tap target: "${(e.textContent || e.ariaLabel || e.id).trim().slice(0, 24)}" ${Math.round(r.width)}×${Math.round(r.height)}`);
  }
  // things off screen that should be on it
  for (const e of [document.getElementById('peek'), document.querySelector('.rail'), document.querySelector('.top')]) {
    if (!e || !vis(e)) continue; const r = e.getBoundingClientRect();
    if (r.left < -1 || r.right > innerWidth + 1 || r.top < -1 || r.bottom > innerHeight + 1) out.push(`${e.id || e.className.split(' ')[0]} runs off screen`);
  }
  // the selection, the panel and the card agree, and what's picked can be seen
  const A = window.__atlas, st = A.st, svg = document.getElementById('map').getBoundingClientRect();
  if (st.sel) { const name = st.sel.town || st.sel.r || st.sel.t, h2 = document.querySelector('#pbody h2');
    if (st.tab === 'place' && h2 && h2.textContent !== name && !(phone && st.sheet === 'closed')) out.push(`panel says "${h2.textContent}" but "${name}" is selected`);
    const sl = document.querySelector('.selline'); const r = sl && sl.getBoundingClientRect();
    // while a card shows another place, the map frames the card's place, so the panel's selection may be out of view
    const pk = document.getElementById('peek'), card = pk && !pk.hidden ? (pk.querySelector('h3') || {}).textContent : '';
    if (r && r.width && (!card || card === name) && (r.right < svg.left || r.left > svg.right || r.bottom < svg.top || r.top > svg.bottom)) out.push(`selected "${name}" is off the map view`); }
  // a card's events sit in a fold, each with Read more / Read full article, as everywhere else
  { const pk = document.getElementById('peek');
    if (pk && !pk.hidden) { const loose = [...pk.querySelectorAll('.ev, .pev')].filter(e => !e.closest('details.hist'));
      if (loose.length) out.push(`a card lists ${loose.length} event(s) outside an Events fold`);
      const bare = [...pk.querySelectorAll('details.hist .ev')].filter(e => !e.querySelector('a.full'));
      if (bare.length) out.push(`${bare.length} event(s) in a card have no "Read full article" link`); } }
  // one place lit at a time: while a card shows a place, the panel's outline of another place mustn't stay on the map
  { const pk = document.getElementById('peek'), sl = document.querySelector('.selline'), pl = document.querySelector('.peekline');
    if (pk && !pk.hidden && pl && pl.getAttribute('d') && sl && sl.getAttribute('d') && sl.getAttribute('d') !== pl.getAttribute('d')) {
      const cs = getComputedStyle(sl), r = sl.getBoundingClientRect();
      const heavy = [...document.querySelectorAll('.outline.sel')].some(o => parseFloat(getComputedStyle(o).strokeWidth) > 2);
      if (heavy) out.push(`two places lit: the card shows "${(pk.querySelector('h3') || {}).textContent}" but the selected territory keeps its heavy border`);
      if (cs.display !== 'none' && cs.visibility !== 'hidden' && +cs.opacity > 0.05 && r.width > 0)
        out.push(`two places lit: the card shows "${(pk.querySelector('h3') || {}).textContent}" but "${st.sel ? (st.sel.town || st.sel.r || st.sel.t) : st.iso}" is still outlined`); } }
  // the page itself never scrolls (only its panels do): a few stray pixels shift everything when a control is used
  if (!phone && document.documentElement.scrollHeight > innerHeight + 1) out.push(`the page is ${document.documentElement.scrollHeight - innerHeight}px taller than the window, so it can scroll`);
  // a card doesn't link its own name: tapping it would only reopen the same card
  { const pk = document.getElementById('peek'), t = pk && !pk.hidden && (pk.querySelector('#peek-h') || {}).textContent;
    if (t) { const self = [...pk.querySelectorAll('button.plink')].find(b => b.textContent.trim() === t.trim()); if (self) out.push(`the card for "${t}" links its own name`); } }
  // a fold with nothing in it, but filters to filter it by
  for (const d of document.querySelectorAll('#pbody details[open], #peek details[open]'))
    if (d.querySelector(':scope > .evtypes') && !d.querySelector('.ev, .pev') && /\(0\)/.test((d.querySelector('summary') || {}).textContent || '')) {
      const all = d.querySelector('.empty'); if (all && !/types shown/.test(all.textContent)) out.push(`"${d.querySelector('summary').textContent}" offers type filters over nothing`); }
  // armies sent in a season whose Winds of War are out aren't "not yet reported"
  { const SS = (window.__ATLAS__ || {}).seasons || [];
    if (SS.length && st.s < SS.length - 1 && /Armies sent, not yet reported/.test(document.body.innerText)) out.push(`a past season (${SS[st.s]}) says "Armies sent, not yet reported"`); }
  // a place reached from another place or nation offers a way back to it
  if (st.sel && st.tab === 'place' && st.back.length && !(phone && st.sheet === 'closed') && !document.querySelector('#pbody button.back'))
    out.push(`no Back button on "${st.sel.town || st.sel.r || st.sel.t}", reached from another place`);
  // punctuation stranded at the start of a line, away from the word or link before it (". The Senate…")
  for (const para of document.querySelectorAll('#pbody p, #peek p')) {
    if (!para.offsetParent) continue;
    const w = document.createTreeWalker(para, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      const m = /^[.,;:!?)]/.exec(n.textContent); if (!m || !n.previousSibling) continue;
      const r = document.createRange(); r.setStart(n, 0); r.setEnd(n, 1); const a = r.getBoundingClientRect();
      // compare with the last line of what comes before (a link can wrap over two lines)
      const pr = n.previousSibling.getClientRects ? [...n.previousSibling.getClientRects()] : [];
      const prev = pr.length ? pr[pr.length - 1] : null;
      if (prev && a.top > prev.top + prev.height / 2) { out.push(`"${m[0]}" starts a line on its own after "${n.previousSibling.textContent.slice(-20)}"`); break; }
    }
  }
  return out;
}

// A control that changes the panel in place (a filter chip, a fold) must stay where it was: the panel mustn't jump
// back to the top or slide away under your finger. The two actions below record where they tapped; after the step
// the same control is found again and must not have moved more than STILL pixels.
// after turning the phone, what was lit (a card's place, else the selection) is still mostly in the part of the map
// that shows: not under the info sheet or the card
async function stillSeen(p, how) {
  await p.waitForTimeout(700);
  const r = await p.evaluate(() => {
    const vis = e => e && !e.hidden && getComputedStyle(e).display !== 'none';
    const pk = document.getElementById('peek'), pl = document.querySelector('.peekline'), sl = document.querySelector('.selline');
    const line = vis(pk) && pl && pl.getAttribute('d') ? pl : sl && sl.getAttribute('d') ? sl : null; if (!line) return null;
    const m = document.getElementById('map').getBoundingClientRect(); let L = m.left, R = m.right, T = m.top, B = m.bottom;
    // only the part inside the map counts: a place running off the map's own edge (Tsirku, past the top) can't be
    // brought further in; what matters is what the sheet or the card hides
    const q = line.getBoundingClientRect(), o = { left: Math.max(q.left, L), right: Math.min(q.right, R), top: Math.max(q.top, T), bottom: Math.min(q.bottom, B) };
    o.width = o.right - o.left; o.height = o.bottom - o.top; if (o.width <= 0 || o.height <= 0) return null;
    const pn = document.getElementById('panel'), pr = pn.getBoundingClientRect();
    if (pr.top < B && pr.bottom > T && pr.width) { if (pr.left > m.left + m.width * 0.25) R = Math.min(R, pr.left); else B = Math.min(B, pr.top); }
    if (vis(pk)) { const k = pk.getBoundingClientRect(); if (k.width < m.width * 0.7) R = Math.min(R, k.left); else T = Math.max(T, k.bottom); }
    const ix = Math.max(0, Math.min(R, o.right) - Math.max(L, o.left)), iy = Math.max(0, Math.min(B, o.bottom) - Math.max(T, o.top));
    const shown = Math.min(o.width, R - L) * Math.min(o.height, B - T);  // a place bigger than the view only needs to fill it
    return { frac: shown > 0 ? ix * iy / shown : 0, what: line.classList.contains('peekline') ? "the card's place" : 'the selection' }; });
  if (r && r.frac < 0.8) turnMiss = `turned ${how}, ${r.what} is only ${Math.round(r.frac * 100)}% in the part of the map that shows`;
}
let turnMiss = null;
const STILL = 30; let anchor = null, townMiss = null, closeMiss = null, fightMiss = null, backMiss = null;
async function tapInPlace(p, ph, sel) {
  if (ph && await p.evaluate(() => window.__atlas.st.sheet === 'closed')) { await p.tap('#handle'); await p.waitForTimeout(200); }
  const n = await p.locator(sel).count(); if (!n) return null;
  const l = p.locator(sel).nth(Math.floor(rnd() * n));
  await l.evaluate(e => e.scrollIntoView({ block: 'center' })); await p.waitForTimeout(150);
  const text = (await l.textContent()).trim(), top = (await l.boundingBox()).y;
  // which of the controls with this text it is ("Read more" appears many times), to find the same one afterwards
  const nth = await l.evaluate((e, [s, t]) => [...document.querySelectorAll(s)].filter(x => x.offsetParent && x.textContent.trim() === t).indexOf(e), [sel.replace(/:visible/g, ''), text]);
  // folds the reader has opened must stay open when the panel redraws
  const openFolds = sel.includes('chips') ? await p.evaluate(() => [...document.querySelectorAll('#pbody details[open] > summary')].filter(x => x.offsetParent).map(x => x.textContent.trim())) : [];
  ph ? await l.tap() : await l.click();
  anchor = { sel, text, top, nth, openFolds }; return text;
}
async function uncoverMapControls(p, phone) {
  if (phone && await p.locator('#panel[data-sheet="full"]').count() && await p.evaluate(() => innerHeight > innerWidth))
    await p.tap('#handle');
}

const touchers = new WeakMap();  // a touch-event channel per phone page
const ACTIONS = {
  // a town picked from a region's list opens as a page in the panel; a card is only for names in running text
  'open a town from Towns and places': async (p, ph) => {
    const f = p.locator('#pbody details.towns > summary:visible'); if (!(await f.count())) return null;
    await f.first().evaluate(e => { e.scrollIntoView({ block: 'center' }); if (!e.parentElement.open) e.click(); }); await p.waitForTimeout(200);
    const l = p.locator('#pbody details.towns button.town:visible'); const n = await l.count(); if (!n) return null;
    const b = l.nth(Math.floor(rnd() * n)); const t = (await b.textContent()).trim(); ph ? await b.tap() : await b.click(); await p.waitForTimeout(500);
    const card = await p.locator('#peek:not([hidden])').count(), h2 = await p.locator('#pbody h2').first().textContent().catch(() => '');
    if (card || h2 !== t) townMiss = `"${t}" from Towns and places opened ${card ? 'a card' : 'the panel at "' + h2 + '"'}, not its page in the panel`;
    return t; },
  'toggle an event type': (p, ph) => tapInPlace(p, ph, '#pbody .chips button:visible'),
  'open or close a fold in the panel': (p, ph) => tapInPlace(p, ph, '#pbody details > summary:visible'),
  'tap the map': async (p, ph) => { const r = await p.evaluate(() => { const b = document.getElementById('map').getBoundingClientRect(); return [b.left, b.top, b.width, b.height]; });
    const x = r[0] + r[2] * (0.15 + 0.7 * rnd()), y = r[1] + r[3] * (0.15 + 0.55 * rnd()); ph ? await p.touchscreen.tap(x, y) : await p.mouse.click(x, y); return `at ${Math.round(x)},${Math.round(y)}`; },
  'open the panel': async (p, ph) => { if (!ph) return null; await p.tap('#handle'); return ''; },
  'follow a link in the panel': async p => { const n = await p.locator('#pbody .plink:visible').count(); if (!n) return null; const l = p.locator('#pbody .plink:visible').nth(Math.floor(rnd() * Math.min(n, 12))); const t = await l.textContent(); await l.click(); return t; },
  'follow a link in the card': async p => { const n = await p.locator('#peek .plink:visible').count(); if (!n) return null; const l = p.locator('#peek .plink:visible').nth(Math.floor(rnd() * n)); const t = await l.textContent(); await l.click(); return t; },
  // a battle, skirmish or campaign from a list or callout opens its fight card, which must name a fight and show the wiki's record
  'open a fight': async (p, ph) => { const l = p.locator('#pbody .fbtn:visible, #peek .fbtn:visible'); let n = await l.count();
    if (!n) { // open the season's fighting folds, as a person looking for the fighting would
      const f = p.locator('#pbody details:not([open]) > summary:visible').filter({ hasText: /^(Military action|Battles|Skirmishes)/ });
      if (!await f.count()) return null; const s = f.first(); await s.scrollIntoViewIfNeeded(); ph ? await s.tap() : await s.click(); await p.waitForTimeout(400);
      n = await l.count(); if (!n) return null; }
    const b = l.nth(Math.floor(rnd() * n)); const t = (await b.textContent()).trim(); await b.scrollIntoViewIfNeeded(); ph ? await b.tap() : await b.click(); await p.waitForTimeout(500);
    if (!await p.locator('#peek .ffacts').count()) fightMiss = `"${t}" didn't open a fight card`;
    else if (!(await p.locator('#peek-h').textContent()).trim()) fightMiss = `the fight card for "${t}" has no title`;
    return t; },
  'card: Back': async p => { if (!await p.locator('#peek .pback:visible').count()) return null; await p.click('#peek .pback'); return ''; },
  'card: close': async p => { if (!await p.locator('#peek .x:visible').count()) return null;
    // on a phone the card names what closing it returns to; that's what must be there afterwards
    const note = await p.locator('#peek .xnote').textContent().catch(() => null);
    await p.click('#peek .x'); await p.waitForTimeout(300);
    const m = note && /^Close to return to (.+)$/.exec(note.trim());
    if (m && m[1] !== 'the map') { const t = (await p.locator('#htitle').textContent()).trim(); if (t !== m[1]) closeMiss = `the card said "Close to return to ${m[1]}" but closing it showed "${t}"`; }
    return note || ''; },
  'card: Open in Info': async p => { if (!await p.locator('#peek .open:visible').count()) return null; await p.click('#peek .open'); return ''; },
  'next season': async p => { await p.click('#next'); return ''; },
  'previous season': async p => { await p.click('#prev'); return ''; },
  'pick a season from the list (phone)': async (p, ph) => { if (!ph) return null; await p.tap('#now'); await p.waitForTimeout(150); const n = await p.locator('#spick button').count(); const i = Math.floor(rnd() * n); await p.locator('#spick button').nth(i).scrollIntoViewIfNeeded(); await p.locator('#spick button').nth(i).tap(); return `#${i}`; },
  'zoom in': async (p, ph) => { await uncoverMapControls(p, ph); await p.click('#zin'); await p.click('#zin'); return ''; },
  'zoom out': async (p, ph) => { await uncoverMapControls(p, ph); await p.click('#zout'); return ''; },
  'drag the map': async (p, ph) => { const r = await p.evaluate(() => { const m = document.getElementById('map'), b = m.getBoundingClientRect();
      // start where the map itself is under the finger, not a card or the sideways panel covering its middle
      for (let fx = 0.5; fx > 0.1; fx -= 0.05) for (const fy of [0.5, 0.35, 0.65]) {
        const x = b.left + b.width * fx, y = b.top + b.height * fy; if (m.contains(document.elementFromPoint(x, y))) return [x, y]; }
      return [b.left + b.width / 2, b.top + b.height / 2]; });
    const dx = (rnd() - 0.5) * 300, dy = (rnd() - 0.5) * 250;
    if (ph) { // a finger on a phone, which moves the phone's own drawing of the map
      const c = touchers.get(p) || touchers.set(p, await p.context().newCDPSession(p)).get(p);
      const t = (type, pts) => c.send('Input.dispatchTouchEvent', { type, touchPoints: pts.map(([x, y], id) => ({ x, y, id })) });
      await t('touchStart', [r]); for (let i = 1; i <= 12; i++) await t('touchMove', [[r[0] + dx * i / 12, r[1] + dy * i / 12]]); await t('touchEnd', []);
    } else { await p.mouse.move(r[0], r[1]); await p.mouse.down(); await p.mouse.move(r[0] + dx, r[1] + dy, { steps: 6 }); await p.mouse.up(); }
    return `by ${Math.round(dx)},${Math.round(dy)}`; },
  // the phone's own Back: closes the last thing opened, and never leaves the page while something is still open
  'the phone\'s Back': async (p, ph) => { if (!ph) return null; await p.waitForTimeout(150); const was = await p.evaluate(() => window.__atlas.back()); if (!was.open) return null;
    await p.goBack({ waitUntil: 'commit', timeout: 3000 }).catch(() => {}); await p.waitForTimeout(500);
    const now = await p.evaluate(() => window.__atlas && window.__atlas.back()).catch(() => null);
    if (!now) backMiss = 'Back left the page with something still open'; else if (now.open !== was.open - 1) backMiss = `Back closed ${was.open - now.open} things, not one`;
    return `${was.open} open`; },
  'Nations tab': async (p, ph) => { if (ph && await p.evaluate(() => window.__atlas.st.sheet === 'closed')) await p.tap('#handle'); await p.click('#tab-holders'); return ''; },
  'pick a nation in the Nations tab': async p => { const n = await p.locator('#pbody .row:visible, #pbody button.nrow:visible').count(); if (!n) return null; const l = p.locator('#pbody .row:visible, #pbody button.nrow:visible').nth(Math.floor(rnd() * Math.min(n, 10))); await l.click(); return ''; },
  'Earlier history tab': async (p, ph) => { if (ph && await p.evaluate(() => window.__atlas.st.sheet === 'closed')) await p.tap('#handle'); await p.click('#tab-history'); return ''; },
  'search for a place': async (p, ph) => { const q = pick(['hol', 'wint', 'mourn', 'the c', 'dawn', 'reik', 'sky', 'wood']); if (ph) await p.tap('#ph-search'); await p.fill('#q', q); await p.waitForTimeout(150); await p.keyboard.press('Enter'); return q; },
  'search for an event': async (p, ph) => { const q = pick(['grendel', 'senate', 'jotun', 'winds of war', 'synod']); if (ph) await p.tap('#ph-search'); await p.fill('#q', q); await p.waitForTimeout(150); await p.keyboard.press('ArrowDown'); await p.keyboard.press('Enter'); return q; },
  'change the label mode': async (p, ph) => { const m = pick(['auto', 'nations', 'territories', 'regions', 'none']); if (ph) { await p.tap('#ph-opts'); await p.waitForTimeout(100); } await p.click('#lab-' + m); if (ph) await p.tap('#ph-opts'); return m; },
  'open the key and pick a nation': async (p, ph) => { if (ph) { await uncoverMapControls(p, ph); await p.tap('#ph-key'); await p.waitForTimeout(150); } const n = await p.locator('#nk button:visible').count(); if (!n) return null; await p.locator('#nk button:visible').nth(Math.floor(rnd() * n)).click(); return ''; },
  'Escape': async p => { await p.keyboard.press('Escape'); return ''; },
  'change the theme': async (p, ph) => { const t = pick(['auto', 'light', 'dark']); if (ph) { await p.tap('#ph-opts'); await p.waitForTimeout(100); } await p.click('#theme-' + t);
    const on = await p.evaluate(() => document.documentElement.dataset.theme || 'auto'); if (ph) await p.tap('#ph-opts');
    if (on !== t) townMiss = `picked the ${t} theme but the page is ${on}`; return t; },
  'toggle colour-blind patterns': async (p, ph) => { if (ph) { await p.tap('#ph-opts'); await p.waitForTimeout(100); } await p.click('#show-cb'); if (ph) await p.tap('#ph-opts'); return ''; },
  'turn the phone sideways': async (p, ph, o) => { if (!ph) return null; await p.setViewportSize({ width: o.viewport.height + 180, height: o.viewport.width }); await stillSeen(p, 'sideways'); return 'sideways'; },
  'turn the phone upright': async (p, ph, o) => { if (!ph) return null; await p.setViewportSize(o.viewport); await stillSeen(p, 'upright'); return ''; },
};

(async () => {
  const b = await chromium.launch(); const report = [];
  // a session that dies early must not look like a clean one: the report is only written at the end
  for (const [dev, opts] of [['phone', { ...devices['iPhone 13'] }], ['desktop', { viewport: { width: 1366, height: 768 } }]]) {
    const ph = dev === 'phone', p = await b.newPage(opts); const errs = [];
    p.on('pageerror', e => errs.push(e.message));
    await p.goto(`http://localhost:${PORT}/index.html`); await p.waitForLoadState('networkidle', { timeout: 6000 }).catch(() => {});
    const names = Object.keys(ACTIONS);
    for (let i = 1; i <= STEPS; i++) {
      let name, did = null;
      // half the time, carry on from what just opened (a link in the card or panel), so long chains of links happen
      const chain = ['follow a link in the card', 'follow a link in the panel', 'card: Back', 'the phone\'s Back', 'open a town from Towns and places'];
      const pageBefore = await p.evaluate(() => (document.querySelector('#pbody h2') || {}).textContent || '');
      for (let tries = 0; tries < 6 && did === null; tries++) { name = rnd() < 0.5 ? pick(chain) : pick(names); try { did = await ACTIONS[name](p, ph, opts); } catch (e) { did = `FAILED: ${e.message.split('\n')[0]}`; } }
      await p.waitForTimeout(450);
      // the selection may leave the screen when you zoom, drag or change a setting yourself; only picking something should show it
      const moving = /zoom|drag|toggle c|label mode|season|Escape/.test(name);
      const probs = [...(await p.evaluate(invariants, ph)).filter(x => !(moving && /off the map view/.test(x))), ...errs.splice(0).map(e => 'page error: ' + e)];
      if (townMiss) { probs.push(townMiss); townMiss = null; }
      if (turnMiss) { probs.push(turnMiss); turnMiss = null; }
      if (closeMiss) { probs.push(closeMiss); closeMiss = null; }
      if (fightMiss) { probs.push(fightMiss); fightMiss = null; }
      if (backMiss) { probs.push(backMiss); backMiss = null; }
      if (ph) { const k = await p.evaluate(() => window.__atlas.back()); if (!k.leaving && k.depth !== k.open) probs.push(`${k.open} thing(s) open, but Back would take ${k.depth} press(es) to close them`); }
      // a page reached anew by a link starts fresh: every event type shown, in both of its filters
      // (a name in running text opens a card instead, and the page under it keeps its filters)
      const pageNow = await p.evaluate(() => (document.querySelector('#pbody h2') || {}).textContent || '');
      if (/link in the panel|search for a place|open a town/.test(name) && did && pageNow !== pageBefore) {
        const off = await p.evaluate(() => [...document.querySelectorAll('#pbody .chips button[aria-pressed=false]')].map(b => b.textContent));
        if (off.length) probs.push(`a newly opened page kept event types switched off from before: ${off.join(', ')}`); }
      // on a phone a card must say what closing it returns to
      if (ph && await p.locator('#peek:not([hidden])').count() && !(await p.locator('#peek .xnote').count())) probs.push('a card on a phone doesn\'t say what closing it returns to');
      // a card that has just opened on another place starts at its top, its title in view
      if (/link in the (card|panel)|card: Back/.test(name) && did) { const top = await p.evaluate(() => { const pk = document.getElementById('peek'); return pk.hidden ? 0 : pk.scrollTop; });
        if (top > 4) probs.push(`a card opened scrolled ${Math.round(top)}px down, its title out of view`); }
      if (anchor) { const a = anchor; anchor = null;
        const y = await p.evaluate(({ sel, text, nth }) => { const e = [...document.querySelectorAll(sel.replace(/:visible/g, ''))].filter(x => x.offsetParent && x.textContent.trim() === text)[Math.max(0, nth)];
          return e ? e.getBoundingClientRect().y : null; }, a);
        if (y === null) probs.push(`the panel jumped: "${a.text}" is gone from view after tapping it`);
        else if (Math.abs(y - a.top) > STILL) probs.push(`the panel jumped: "${a.text}" moved from y ${Math.round(a.top)} to ${Math.round(y)}`);
        if (a.openFolds.length) { const still = await p.evaluate(() => [...document.querySelectorAll('#pbody details[open] > summary')].map(x => x.textContent.trim()));
          for (const f of a.openFolds) if (!still.includes(f) && !/^Events \(|^Earlier history \(/.test(f)) probs.push(`"${f}" closed by itself after switching an event type`); } }
      const file = `${OUT}/${dev}-${String(i).padStart(2, '0')}.png`; await p.screenshot({ path: file });
      report.push({ dev, step: i, action: name + (did ? ' (' + did + ')' : ''), problems: probs, file });
      console.log(`${dev} ${i}: ${name}${did ? ' (' + did + ')' : ''}${probs.length ? '\n    ! ' + probs.join('\n    ! ') : ''}`);
    }
    await p.close();
  }
  fs.writeFileSync(`${OUT}/report.json`, JSON.stringify(report, null, 1));
  await b.close();
})();
