// A fixed tour of every kind of screen, with real clicks, saved at a size you can read: the season overview
// (each fold open), a nation, a territory, a region, a town card, an event, the latest season, and the cards.
// Run it after any change and read every screenshot in full, not just the part you changed: what sits next to
// the change, whether each fold holds what its title says, whether a control is beside what it controls.
//   cd map && python3 -m http.server 8767 &      then      node tests/ui/tour.js <outdir> [port]
// It also switches an event type off and on and fails if the panel moves under your finger.
// Writes <outdir>/<screen>_<NN>_<name>.png (desktop shots are cropped to the panel or card) and
// <outdir>/report.json listing them with any page errors; a run that stops early has no report.
const { chromium, devices } = require('playwright');
const fs = require('fs');
const OUT = process.argv[2] || 'tour'; const PORT = process.argv[3] || 8767;
fs.mkdirSync(OUT, { recursive: true });

(async () => {
  const b = await chromium.launch(); const shots = []; const errors = [];
  for (const [name, opts] of [['desktop', { viewport: { width: 1400, height: 900 } }], ['phone', { ...devices['iPhone 13'] }],
                              ['desktop-dark', { viewport: { width: 1400, height: 900 }, colorScheme: 'dark' }]]) {
    const ctx = await b.newContext({ ...opts, reducedMotion: 'reduce' }); const p = await ctx.newPage();
    p.on('pageerror', e => errors.push(`${name}: ${e.message}`));
    const summaryRequests = [];
    p.on('request', r => {
      const path = new URL(r.url()).pathname;
      if (/\/summaries\/s\d+\.json$/.test(path)) summaryRequests.push(path);
    });
    const phone = name === 'phone'; let n = 0;
    const shot = async (what, sel, area = '#panel') => {
      if (sel) { const l = p.locator(sel).first(); if (await l.count()) await l.scrollIntoViewIfNeeded(); }
      await p.waitForTimeout(250);
      const file = `${OUT}/${name}_${String(++n).padStart(2, '0')}_${what}.png`;
      const clip = !phone && await p.locator(area).first().boundingBox().catch(() => null);
      await p.screenshot(clip && clip.width > 50 ? { path: file, clip } : { path: file });
      shots.push(file);
      if (clip && clip.width > 50) { const whole = file.replace(/\.png$/, '_whole.png'); await p.screenshot({ path: whole }); shots.push(whole); }
    };
    const sheet = async () => { if (!phone) return; for (let i = 0; i < 2; i++) { if (await p.evaluate(() => document.getElementById('panel').dataset.sheet) === 'full') return; await p.tap('#htitle'); await p.waitForTimeout(350); } };
    const search = async (q) => { if (phone) await p.tap('#ph-search'); await p.locator('#q').fill(q); await p.waitForTimeout(500); await p.locator('#results > *').first().click(); await p.waitForTimeout(1000); await sheet(); };
    // a place's "Events (N)" box: open it (it stays as you left it from place to place)
    const openEvents = async () => { const s = p.locator('#pbody > details.hist > summary', { hasText: /^Events \(/ }).first();
      if (!(await s.count())) return; if (!(await s.evaluate(e => e.parentElement.open))) { await s.scrollIntoViewIfNeeded(); await s.click(); await p.waitForTimeout(300); } };
    const fold = async (title) => { const s = p.locator(`#pbody details > summary:has-text("${title}")`).first(); if (!(await s.count())) return false; await s.scrollIntoViewIfNeeded(); await s.click(); await p.waitForTimeout(300); return true; };

    await p.goto(`http://localhost:${PORT}/index.html`); await p.waitForLoadState('networkidle', { timeout: 6000 }).catch(() => {}); await p.waitForTimeout(1200);
    if (await p.locator('#pbody .ev').count() || summaryRequests.length) {
      errors.push(`${name}: the closed Events fold loaded event cards or season summaries`);
    }
    // the season overview, from the top, then each fold opened in turn
    await p.locator('button[aria-label="Previous season"]:visible').first().click(); await p.waitForTimeout(600); await sheet();
    await shot('season_top', '#pbody h2');
    // Pre-Anvil, its Military action list and At Anvil are folds: open each as a person would
    const openFold = async (title) => { const x = p.locator(`#pbody details > summary:has-text("${title}")`).first(); if (!(await x.count())) return false;
      if (!(await x.evaluate(e => e.parentElement.open))) { await x.scrollIntoViewIfNeeded(); phone ? await x.tap() : await x.click(); await p.waitForTimeout(300); } return true; };
    // on a big screen Pre-Anvil and At Anvil start open, on a phone closed
    { const pre = p.locator('#pbody details.part').first(); if (await pre.count()) { const open = await pre.evaluate(e => e.open);
        if (open === phone) errors.push(`${name}: Pre-Anvil starts ${open ? 'open' : 'closed'}; it should be ${phone ? 'closed on a phone' : 'open on a big screen'}`); } }
    // (on a big screen Pre-Anvil is open already and in the first shot)
    for (const f of ['Pre-Anvil', 'Military action', 'At Anvil']) if (await openFold(f) && (phone || f !== 'Pre-Anvil')) await shot('season_' + f.toLowerCase().replace(/[ -]/g, '_'), `#pbody details[open] > summary:has-text("${f}")`);
    { const mil = p.locator('#pbody .mil .plink').first();  // a place in the military list opens its card
      if (await mil.count()) { const n = (await mil.textContent()).trim(); await mil.scrollIntoViewIfNeeded(); phone ? await mil.tap() : await mil.click(); await p.waitForTimeout(900);
        if ((await p.locator('#peek-h').textContent().catch(() => '')).trim() !== n) errors.push(`${name}: ${n} in Military action didn't open its card`);
        await shot('season_military_card', null, '#peek'); await p.locator('#peek .x').click(); await p.waitForTimeout(500); await sheet(); } }
    { const fb = p.locator('#pbody .mil .fbtn').first();  // a fight in the military list opens its own card: who, why, how it went
      if (await fb.count()) { await fb.scrollIntoViewIfNeeded(); phone ? await fb.tap() : await fb.click(); await p.waitForTimeout(900);
        if (!(await p.locator('#peek .ffacts').count())) errors.push(`${name}: a campaign in Military action didn't open its fight card`);
        await shot('season_campaign_card', null, '#peek'); await p.locator('#peek .x').click(); await p.waitForTimeout(500); await sheet(); } }
    await shot('season_summary_end', '#pbody .ssum .src');
    for (const f of ['Battles', 'Skirmishes', 'Changes of control', 'Events']) if (await fold(f)) {
      if (f === 'Events' && (!(await p.locator('#pbody .ev:visible').count()) || !summaryRequests.length)) {
        errors.push(`${name}: opening Events didn't load the season's event cards and summaries`);
      }
      await shot('season_' + f.toLowerCase().replace(/ /g, '_'), `#pbody details[open] > summary:has-text("${f}")`);
      await fold(f);
    }
    // a battle and a skirmish open their fight cards, and a place in the card opens its own card with Back to the fight
    for (const [f, cls] of [['Battles', 'batt'], ['Skirmishes', 'skirm']]) if (await fold(f)) {
      const fb = p.locator(`#pbody .${cls} .fbtn`).first();
      if (await fb.count()) { await fb.scrollIntoViewIfNeeded(); phone ? await fb.tap() : await fb.click(); await p.waitForTimeout(900);
        if (!(await p.locator('#peek .ffacts').count())) errors.push(`${name}: a row in ${f} didn't open its fight card`);
        await shot('fight_' + cls, null, '#peek');
        // the tour is a season back, whose results are out: nothing here can still be "not reported yet", and a fight
        // with no result (or not taken) mustn't be headed as if it was fought
        { const badge = await p.locator('#peek .fres').first().innerText().catch(() => ''), heads = (await p.locator('#peek .psh').allInnerTexts()).join('|');
          if (/not reported yet/i.test(badge)) errors.push(`${name}: a ${f} card in a past season says "${badge}"`);
          if (/no result|not taken/i.test(badge) && /who fought|how it went/i.test(heads)) errors.push(`${name}: a ${f} card marked "${badge}" is headed as if fought (${heads})`); }
        // read to the end: the Aftermath and where the account came from, with the close button still in reach
        await p.locator('#peek .ffacts .src').last().scrollIntoViewIfNeeded(); await p.waitForTimeout(300); await shot('fight_' + cls + '_end', null, '#peek');
        { const [x, k] = await Promise.all(['#peek .x', '#peek'].map(q => p.locator(q).first().boundingBox()));
          if (!x || x.y < k.y - 1 || x.y + x.height > k.y + k.height) errors.push(`${name}: scrolled to the end of a fight card, its close button is out of sight`); }
        await p.locator('#peek .x').scrollIntoViewIfNeeded(); await p.locator('#peek').evaluate(e => { e.scrollTop = 0; });
        const pl = p.locator('#peek .sub .plink').first();
        if (cls === 'batt' && await pl.count()) { phone ? await pl.tap() : await pl.click(); await p.waitForTimeout(800); await shot('fight_place', null, '#peek');
          if (!(await p.locator('#peek .pback').count())) errors.push(`${name}: a place opened from a fight card has no Back`);
          else { await p.locator('#peek .pback').click(); await p.waitForTimeout(600); if (!(await p.locator('#peek .ffacts').count())) errors.push(`${name}: Back from a place didn't return to the fight card`); } }
        await p.locator('#peek .x').click(); await p.waitForTimeout(500); await sheet(); }
      await fold(f); }
    await shot('season_after_folds', '#pbody h3:has-text("Territories")');
    // the latest season
    for (let i = 0; i < 2; i++) { await p.locator('button[aria-label="Next season"]:visible').first().click(); await p.waitForTimeout(400); }
    await shot('latest_season_top'); await shot('latest_season', '#pbody .ssum');
    // a nation, a territory, a region, each from the top and at its events
    await search('Wintermark'); await shot('nation_top');
    await fold('Key history'); await shot('nation_key_history', '#pbody details.khist'); await fold('Key history');
    const order = await p.evaluate(() => [...document.querySelectorAll('#pbody h3')].map(x => x.textContent).filter(t => /^(In |Lands in)/.test(t)).map(t => t.split(' ')[0]));
    if (order.join() !== 'In,Lands') errors.push(`${name}: a nation's "In <season>" should come before "Lands in <season>" (got ${order.join(', ')})`);
    // on a phone a nation's lands and a territory's regions are folds: open them, as a person would, to see them
    if (phone) await fold('territor'); await shot('nation_lands', '#pbody h3:has-text("Lands in")'); await shot('nation_events_folded', '#pbody > details.hist > summary'); await openEvents(); await shot('nation_events', '#pbody .evtypes');
    await search('Bregasland'); await shot('territory_top'); if (phone) await fold('Regions'); await shot('territory_regions', '#pbody h3:has-text("Regions"), #pbody summary:has-text("Regions")'); await openEvents(); await shot('territory_events', '#pbody .evtypes');
    { const rf = p.locator('#pbody details > summary', { hasText: /^Regions \(/ }).first();  // on a phone the list is folded
      if (await rf.count() && !(await rf.evaluate(e => e.parentElement.open))) { await rf.scrollIntoViewIfNeeded(); phone ? await rf.tap() : await rf.click(); await p.waitForTimeout(300); } }
    await p.locator('#pbody button.row:has-text("Gravenmarch")').click(); await p.waitForTimeout(1000); await sheet();
    await shot('region_top'); await fold('Towns and places'); await shot('region_towns', '#pbody details.towns'); await openEvents(); await shot('region_events', '#pbody .evtypes');
    // switching an event type off and on again leaves the chip where it was (the panel once jumped to the top)
    // with no events this season there are no filters there (nothing to filter): use Earlier history's
    if (!(await p.locator('#pbody .chips button:visible:has-text("Wind of War")').count())) { await fold('Earlier history'); await fold('Events ('); }
    for (const step of ['off', 'on']) {
      const c = p.locator('#pbody .chips button:visible:has-text("Wind of War")').first(); await c.evaluate(e => e.scrollIntoView({ block: 'center' })); await p.waitForTimeout(150);
      const y0 = (await c.boundingBox()).y; phone ? await c.tap() : await c.click(); await p.waitForTimeout(400);
      const y1 = (await p.locator('#pbody .chips button:visible:has-text("Wind of War")').first().boundingBox()).y;
      if (Math.abs(y1 - y0) > 30) errors.push(`${name}: the panel jumped when an event type was switched ${step}: the chip moved from y ${Math.round(y0)} to ${Math.round(y1)}`);
      await shot('region_type_' + step);
    }
    // a town picked from the region's list opens as a page in the panel (a card is only for names in running text)
    const tb = p.locator('#pbody details.towns button.town').first(); const tn = (await tb.textContent()).trim();
    await tb.scrollIntoViewIfNeeded(); const s0 = await p.locator('#pbody').evaluate(e => e.scrollTop);
    phone ? await tb.tap() : await tb.click(); await p.waitForTimeout(1000); await sheet();
    if (await p.locator('#peek:not([hidden])').count()) errors.push(`${name}: "${tn}" from Towns and places opened a card instead of its page`);
    if ((await p.locator('#pbody h2').first().textContent()) !== tn) errors.push(`${name}: "${tn}" from Towns and places didn't open its page in the panel`);
    await shot('town_page'); await openEvents();
    // a town with nothing this season: its events are in Earlier history
    if (!(await p.locator('#pbody > details.hist > summary', { hasText: /^Events \(/ }).count())) { await fold('Earlier history'); await fold('Events ('); }
    await shot('town_events', '#pbody details[open] .ev');
    await p.locator('#pbody').evaluate(e => e.scrollTop = 0); await p.locator('#pbody button.back').click(); await p.waitForTimeout(800); await sheet();
    if ((await p.locator('#pbody h2').first().textContent()) !== 'Gravenmarch') errors.push(`${name}: Back from ${tn} didn't return to Gravenmarch`);
    { const s1 = await p.locator('#pbody').evaluate(e => e.scrollTop);  // Back puts the reader where they were
      if (Math.abs(s1 - s0) > 40) errors.push(`${name}: Back from ${tn} went to scroll ${Math.round(s1)}, not back to where the reader was (${Math.round(s0)})`); }
    await shot('town_back');
    // a town's card, from its name in running text, then an event from it
    const tl = p.locator(`#pbody .psum button.plink:text-is("${tn}")`).first();
    if (await tl.count()) { await tl.click(); await p.waitForTimeout(1200); await shot('town_card', null, '#peek');
      const ef = p.locator('#peek details.hist > summary').first();  // the card's events, folded as everywhere else
      if (await ef.count()) { await ef.click(); await p.waitForTimeout(300); await shot('town_card_events', '#peek details.hist .ev', '#peek'); } }
    // a phone turned sideways with a place picked and the panel open: the place must stay in view beside the panel
    if (phone) { await search('Raineach'); const vp = p.viewportSize(); await p.setViewportSize({ width: vp.height + 180, height: vp.width }); await p.waitForTimeout(900);
      const seen = await p.evaluate(() => { const r = document.querySelector('.selline').getBoundingClientRect(), m = document.getElementById('map').getBoundingClientRect(), pn = document.getElementById('panel').getBoundingClientRect();
        const R = pn.top <= m.top + 10 ? Math.min(m.right, pn.left) : m.right; return r.width > 0 && r.left >= m.left - 2 && r.right <= R + 2 && r.top >= m.top - 2 && r.bottom <= m.bottom + 2; });
      if (!seen) errors.push(`${name}: turned sideways, the picked place isn't in view beside the panel`);
      await shot('sideways_place', null, 'body'); await p.setViewportSize(vp); await p.waitForTimeout(500); }
    // a nation's card, from the map key
    if (phone) { await p.tap('#ph-key').catch(() => {}); await p.waitForTimeout(400); }
    const k = p.locator('.nkey :text("Dawn"):visible, #nkey :text("Dawn"):visible, .legend :text("Dawn"):visible').first();
    if (await k.count()) { await k.click(); await p.waitForTimeout(1000); await shot('nation_from_key', null, (await p.locator('#peek:visible').count()) ? '#peek' : '#panel'); }
    // journeys: chains of links the way people use the atlas, with the whole screen saved at every hop and the
    // map's outlines checked against what the card and panel show (the bugs live in what's carried between hops)
    const lit = async (where) => { const r = await p.evaluate(() => { const pk = document.getElementById('peek'), sl = document.querySelector('.selline'), pl = document.querySelector('.peekline');
        if (!pk.hidden && pl.getAttribute('d') && sl.getAttribute('d') && sl.getAttribute('d') !== pl.getAttribute('d') && getComputedStyle(sl).display !== 'none') return (pk.querySelector('h3') || {}).textContent; return null; });
      if (r) errors.push(`${name}: ${where}: the card shows ${r} but another place is still outlined`); };
    const hop = async (what) => {
      await p.waitForTimeout(700); await lit(what);
      // On a newly opened phone card, More must clear the fade before the reader scrolls.
      if (phone && /^(2|8)_card_/.test(what)) {
        const overlap = await p.locator('#peek').evaluate(card => {
          const more = card.querySelector('p:not([hidden]) button.moreov');
          if (card.hidden || !more) return 0;
          const fade = parseFloat(getComputedStyle(card, '::after').height) || 0;
          const bottom = card.getBoundingClientRect().top + card.clientTop + card.clientHeight;
          return more.getBoundingClientRect().bottom - (bottom - fade);
        });
        if (overlap > 0) errors.push(`${name}: ${what}: More extends ${Math.ceil(overlap)}px into the card fade`);
      }
      const file = `${OUT}/${name}_${String(++n).padStart(2, '0')}_journey_${what}.png`; await p.screenshot({ path: file }); shots.push(file); };
    const tapLink = async (scope) => { const l = p.locator(`${scope} button.plink:visible`); const k = await l.count(); if (!k) return null;
      const b = l.nth(Math.min(k - 1, 2)); const t = (await b.textContent()).trim(); await b.scrollIntoViewIfNeeded();
      lastTop = await p.locator(scope.split(' ')[0]).evaluate(e => e.scrollTop); phone ? await b.tap() : await b.click(); return t; };
    let lastTop = 0;
    await p.goto(`http://localhost:${PORT}/index.html`); await p.waitForLoadState('networkidle', { timeout: 6000 }).catch(() => {}); await p.waitForTimeout(1200);
    // 1: a nation picked on the map, then links from card to card, Back, close
    if (phone) { await p.tap('#ph-opts'); await p.waitForTimeout(150); } await p.click('#lab-nations'); if (phone) await p.tap('#ph-opts'); await p.waitForTimeout(400);
    // the season after an Anvil whose Winds of War aren't out shows where the armies were sent, with its key line
    const lastWith = await p.evaluate(() => { const A = window.__ATLAS__; return Object.keys(A.sent || {}).length ? Math.max(...Object.keys(A.sent).map(Number)) : -1; });
    if (lastWith >= 0) { const nx = p.locator('button[aria-label="Next season"]:visible').first(); const stepped = await nx.isEnabled(); if (stepped) { await nx.click(); await p.waitForTimeout(700); }
    const sent = await p.evaluate(() => [...document.querySelectorAll('.sent')].filter(e => e.style.display !== 'none').length);
      if (phone) { await p.tap('#ph-key'); await p.waitForTimeout(300); }  // on a phone the key is folded behind its button
      const key = await p.locator('.skey:visible').count();
      if (phone) { await p.tap('#ph-key'); await p.waitForTimeout(300); }
      if (!sent) errors.push(`${name}: the latest season has armies sent at the last Anvil but none show on the map`);
      if (sent && !key) errors.push(`${name}: armies sent show on the map but the key doesn't explain them`);
      if (stepped) { await p.locator('button[aria-label="Previous season"]:visible').first().click(); await p.waitForTimeout(700); } }  // back to where the tour was
    // every hatched region has a reason: a change of control through fighting, or a war report plus armies sent there.
    // Before the first season with the Military Council's orders, the war report itself is the reason (build.py
    // report_fighting: a section about the territory where Imperial armies fought), so it needs only to name the territory
    { const bad = await p.evaluate(() => { const A = window.__ATLAS__, out = [];
        const firstOrders = Math.min(...Object.keys(A.ordered || {}).map(Number));
        for (const [t, rs] of Object.entries(A.contested || {})) for (const [r, v] of Object.entries(rs)) for (const i of Object.keys(v)) {
          const fought = A.control.changes.some(c => c.s == i && c.t === t && (!c.r || c.r === r) && ["conquered", "liberated", "lost"].includes(c.kind) && !c.nf);
          const reported = A.events.some(e => e.s == i && e.ty === "Wind of War" && e.pl[t] && (!e.pl[t].length || e.pl[t].includes(r)));
          const reportedT = A.events.some(e => e.s == i && e.ty === "Wind of War" && e.pl[t]);
          const armies = ((A.ordered || {})[i] || []).includes(t);
          if (!fought && !(reported && armies) && !(+i < firstOrders && reportedT)) out.push(`${t}/${r} in ${A.seasons[i]}`); }
        return out; });
      if (bad.length) errors.push(`${name}: hatched with no change of control by fighting, nor a war report where armies were sent: ${bad.slice(0, 5).join(', ')}`); }
    // a territory no nation holds (Tsirku) keeps its own name in nation view, or it's a blank block
    if (!(await p.evaluate(() => [...document.querySelectorAll('#map text')].some(t => /^tsirku$/i.test(t.textContent.trim()) && getComputedStyle(t).display !== 'none' && t.getBoundingClientRect().width > 0))))
      errors.push(`${name}: Tsirku, which no nation holds, has no name in nation view`);
    const wm = await p.evaluate(() => { const L = [...document.querySelectorAll('text')].find(x => /^Wintermark$/i.test(x.textContent.trim())); const r = L.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height + 12]; });
    phone ? await p.touchscreen.tap(...wm) : await p.mouse.click(...wm); await hop('1_wintermark_on_map');
    await sheet(); const kh = p.locator('#pbody details.khist > summary'); if (await kh.count()) { await kh.scrollIntoViewIfNeeded(); await kh.click(); }
    const a1 = await tapLink('#pbody details.khist'); await hop('2_card_' + a1);
    { const lit = await p.evaluate(() => [...document.querySelectorAll('#map path.sea:not(.wrip)')].filter(e => !e.classList.contains('dim')).length);  // sea territories fade with the land
      if (await p.locator('#peek:not([hidden])').count() && lit) errors.push(`${name}: a card is open but ${lit} sea${lit === 1 ? '' : 's'} didn't fade with the land`); }
    const a2 = await tapLink('#peek'); if (a2) await hop('3_card_' + a2);
    const a3 = await tapLink('#peek'); if (a3) await hop('4_card_' + a3);  // a card with no other place named has nowhere to go
    if (await p.locator('#peek .pback').count()) { const want = lastTop; await p.locator('#peek .pback').click(); await hop('5_card_back');
      const got = await p.locator('#peek').evaluate(e => e.scrollTop);
      if (Math.abs(got - want) > 40) errors.push(`${name}: the card's Back went to scroll ${Math.round(got)}, not back to where the reader was (${Math.round(want)})`); }
    if (await p.locator('#peek .x').count()) { await p.locator('#peek .x').click(); await hop('6_card_closed'); }
    // 2: an event, a place in it, its card, then Open in Info
    await search('Only forward'); await hop('7_event');
    const a4 = await tapLink('#pbody'); await hop('8_card_' + a4);
    if (await p.locator('#peek .open').count()) { await p.locator('#peek .open').click(); await p.waitForTimeout(900);
      // what the panel now shows is outlined in the part of the map still showing (above a phone's sheet)
      const seen = await p.evaluate(() => { const m = document.getElementById('map').getBoundingClientRect(), pn = document.getElementById('panel').getBoundingClientRect();
        const sl = document.querySelector('.selline'), r = sl && sl.getBoundingClientRect(); if (!r || !r.width) return 'no outline';
        const bottom = innerWidth <= 860 && document.getElementById('panel').dataset.sheet !== 'closed' ? Math.min(m.bottom, pn.top) : m.bottom;
        const cx = r.left + r.width / 2, cy = r.top + r.height / 2; return cx > m.left && cx < m.right && cy > m.top && cy < bottom ? '' : 'off the visible map'; });
      if (seen) errors.push(`${name}: after Open in Info the place's outline is ${seen}`);
      await sheet(); await hop('9_open_in_info'); }
    // 3: rivers and lakes. Zoomed out (nation names) they carry no names; zoomed in, their names sit only where
    // no other name is, and a river's name opens its place
    await p.goto(`http://localhost:${PORT}/index.html`); await p.waitForLoadState('networkidle', { timeout: 6000 }).catch(() => {}); await p.waitForTimeout(1200);
    const wnames = () => p.evaluate(() => [...document.querySelectorAll('#map text.wname')].filter(t => getComputedStyle(t).display !== 'none').map(t => t.firstChild.textContent));
    if ((await wnames()).length) errors.push(`${name}: water is named at the nations zoom: ${(await wnames()).join(', ')}`);
    if (!(await p.locator('#map .river path').count())) errors.push(`${name}: no rivers drawn`);
    for (let i = 0; i < 8; i++) { phone ? await p.tap('#zin') : await p.click('#zin'); await p.waitForTimeout(120); }
    await p.waitForTimeout(900); await hop('10_water_zoomed');
    { const clash = await p.evaluate(() => { const vis = e => getComputedStyle(e).display !== 'none' && getComputedStyle(e.parentNode).display !== 'none';
        const all = [...document.querySelectorAll('#map text')].filter(vis).map(e => ({ e, r: e.getBoundingClientRect() })).filter(x => x.r.width > 0);
        const out = [];
        for (const a of all.filter(x => x.e.classList.contains('wname'))) for (const b of all) { if (a === b || b.e.closest('.farnames')) continue;
          const ox = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left), oy = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
          if (ox > 3 && oy > 3) out.push(`${a.e.textContent} on ${b.e.textContent}`); }
        return out; });
      if (clash.length) errors.push(`${name}: river or lake names cover other names: ${clash.slice(0, 5).join(', ')}`); }
    const shown = await wnames();
    if (!shown.length) errors.push(`${name}: zoomed in, no river or lake is named`);
    // a linked name in the part of the map on screen
    const wi = await p.evaluate(() => { const m = document.getElementById('mapwrap').getBoundingClientRect();
      return [...document.querySelectorAll('#map text.wname')].findIndex(t => { const r = t.getBoundingClientRect();
        return t.classList.contains('linked') && getComputedStyle(t).display !== 'none' && r.left > m.left + 10 && r.right < m.right - 60 && r.top > m.top + 10 && r.bottom < m.bottom - 10; }); });
    const wl = p.locator('#map text.wname').nth(Math.max(0, wi));
    if (wi >= 0) { const wn = (await wl.evaluate(t => t.firstChild.textContent)).trim(); phone ? await wl.tap() : await wl.click(); await p.waitForTimeout(900); await sheet(); await hop('11_water_place_' + wn);
      const h2 = (await p.locator('#pbody h2').first().textContent().catch(() => '')).trim();
      if (h2 !== wn) errors.push(`${name}: clicking the name ${wn} opened "${h2}", not its place`); }
    await ctx.close();
  }
  await b.close();
  fs.writeFileSync(`${OUT}/report.json`, JSON.stringify({ shots, errors }, null, 1));
  console.log(`${shots.length} screenshots in ${OUT}; page errors: ${errors.length ? errors.join(' | ') : 'none'}. Now read every one.`);
  process.exit(errors.length ? 1 : 0);
})();
