// Checks for bugs people reported, each met the way a person meets it: real clicks, taps and keys, and links copied
// from the address bar and opened in a fresh tab (or the page reloaded). One section per GitHub issue:
//   #1  a share link keeps the town or lake that was open (Valashal; Kronevann, clicked on the map)
//   #4  a link to an event keeps the season the timeline was on
//   #5  a season's summaries that failed to download load on a later visit (and aren't asked for again and again)
//   #6  with every event type switched off, the season still says how many events it has, and offers to reset
//   #7  reloading keeps the Earlier history or Nations tab, even with an event open behind it
//   #8  search finds towns, landmarks, rivers and lakes, with their region and territory
//   #9  switching an event type with the keyboard leaves focus on that switch
//   #10 the Great Sinkhole, picked after an event, is what the phone's sheet and the link name
//   #11 the Play button is announced as Pause while playing
//   cd map && python3 -m http.server 8767 &      then      node tests/ui/regressions.js <outdir> [port] [issues, e.g. 1,4]
// Writes <outdir>/<issue>_<NN>_<name>.png and <outdir>/report.json (each issue's problems and screenshots); a run that
// stops early has no report. Exits non-zero if anything fails. Read the screenshots: the checks can't see everything.
const { chromium, devices } = require('playwright');
const fs = require('fs');
const OUT = process.argv[2] || 'regressions', PORT = process.argv[3] || 8767, ONLY = (process.argv[4] || '').split(',').filter(Boolean);
const URL0 = `http://localhost:${PORT}/index.html`;
fs.mkdirSync(OUT, { recursive: true });
const DESKTOP = { viewport: { width: 1400, height: 900 } }, PHONE = { ...devices['iPhone 13'] };
const report = {};

(async () => {
  const b = await chromium.launch();
  // one section: its own problems and screenshots; a page error anywhere in it is a problem too
  const section = async (issue, title, body) => {
    if (ONLY.length && !ONLY.includes(String(issue))) return;
    const r = report['#' + issue] = { title, problems: [], shots: [] }; let n = 0; const ctxs = [];
    const fail = m => r.problems.push(m);
    const open = async (opts, url = URL0, init) => { const ctx = await b.newContext({ ...opts, reducedMotion: 'reduce' }); ctxs.push(ctx);
      if (init) await ctx.addInitScript(init);
      const p = await ctx.newPage(); watch(p); await go(p, url); return p; };
    const watch = p => p.on('pageerror', e => fail(`page error: ${e.message}`));
    const go = async (p, url) => { await p.goto(url); await p.waitForLoadState('networkidle'); await p.waitForTimeout(1200); };
    // a fresh tab in the same browser, opened on an address copied from another
    const freshTab = async (from, url) => { const p = await from.context().newPage(); watch(p); await go(p, url); return p; };
    const shot = async (p, what) => { const f = `${OUT}/${issue}_${String(++n).padStart(2, '0')}_${what}.png`; await p.screenshot({ path: f }); r.shots.push(f); };
    try { await body({ open, freshTab, shot, fail }); } catch (e) { fail(`stopped: ${e.message.split('\n')[0]}`); }
    for (const c of ctxs) await c.close();
    console.log(`#${issue} ${title}: ${r.problems.length ? r.problems.length + ' problem(s)\n' + r.problems.map(x => '    ' + x).join('\n') : 'ok'}`);
  };
  // what a person sees
  const isPhone = p => p.viewportSize().width < 700;
  const tap = (p, l) => isPhone(p) ? l.tap() : l.click();
  const h2 = p => p.locator('#pbody h2').first().textContent().then(x => x.trim()).catch(() => '');
  const crumbs = p => p.locator('#pbody .crumb').allInnerTexts().then(x => x.join(' | '));
  const season = p => p.locator('#now').evaluate(e => e.firstChild.textContent.trim());
  const handle = p => p.locator('#htitle').textContent().then(x => x.trim());
  const selected = p => p.locator('.tabs [aria-selected="true"]').textContent().then(x => x.trim());
  const outlined = p => p.evaluate(() => !!document.querySelector('.selline').getAttribute('d'));
  const address = async p => { await p.waitForTimeout(800); return p.url(); };  // the address catches up a moment after a change
  // on a phone the sheet opens with a tap on its handle; tap until it's at the level wanted
  const sheetTo = async (p, want) => { if (!isPhone(p)) return; for (let i = 0; i < 3; i++) { if (await p.locator('#panel').evaluate(e => e.dataset.sheet) === want) return; await p.tap('#handle'); await p.waitForTimeout(450); } };
  const search = async (p, text, pick) => { if (isPhone(p)) { await p.tap('#ph-search'); await p.waitForTimeout(200); }
    await p.locator('#q').fill(text); await p.waitForTimeout(500);
    const res = pick ? p.locator('#results button', { hasText: pick }).first() : p.locator('#results button').first();
    await tap(p, res); await p.waitForTimeout(1100); };
  const fold = async (p, title) => { const s = p.locator('#pbody details > summary', { hasText: title }).first();
    if (!(await s.evaluate(e => e.parentElement.open))) { await s.scrollIntoViewIfNeeded(); await tap(p, s); await p.waitForTimeout(300); } };

  await section(1, 'a share link keeps the town or lake that was open', async ({ open, freshTab, shot, fail }) => {
    // Hahnmark, then Valasmark from its regions, then Valashal from Valasmark's towns and places, as a person goes
    const p = await open(DESKTOP);
    await search(p, 'Hahnmark', 'Territory');
    await p.locator('#pbody button.row', { hasText: 'Valasmark' }).click(); await p.waitForTimeout(800);
    await fold(p, 'Towns and places'); await p.locator('#pbody details.towns button.town', { hasText: 'Valashal' }).click(); await p.waitForTimeout(900);
    if (await h2(p) !== 'Valashal') fail(`picking Valashal in Valasmark's towns opened "${await h2(p)}"`);
    await shot(p, 'valashal_open');
    const url = await address(p), q = await freshTab(p, url);
    if (await h2(q) !== 'Valashal') fail(`the link to Valashal (${url.split('#')[1]}) opened "${await h2(q)}" in a fresh tab`);
    if (!/Valasmark, Hahnmark/.test(await crumbs(q))) fail(`in the fresh tab the page doesn't say Valashal is in Valasmark, Hahnmark: ${await crumbs(q)}`);
    if (await selected(q) !== 'Valashal') fail(`in the fresh tab the Info tab is named "${await selected(q)}"`);
    if (!(await outlined(q))) fail('in the fresh tab nothing is outlined on the map');
    await shot(q, 'valashal_fresh_tab');
    // the same link on a phone: the sheet's handle names Valashal, and opening the sheet shows it
    const ph = await open(PHONE, url);
    if (await handle(ph) !== 'Valashal') fail(`on a phone the link's sheet is titled "${await handle(ph)}"`);
    await sheetTo(ph, 'full'); if (await h2(ph) !== 'Valashal') fail(`on a phone the link opened "${await h2(ph)}"`);
    await shot(ph, 'valashal_phone');
    // Kronevann, a lake: clicked by its name on the map, zoomed in on Kronemark
    await search(p, 'Kronemark', 'Region');
    // the lake's name on the map (zoomed in further if it has no room yet); a name's text is its first child
    const named = () => p.evaluate(() => [...document.querySelectorAll('#map text.wname')].findIndex(t => t.firstChild.textContent === 'Kronevann'
      && t.classList.contains('linked') && getComputedStyle(t).display !== 'none' && t.getBoundingClientRect().width > 0));
    let i = await named();
    for (let z = 0; z < 4 && i < 0; z++) { await p.click('#zin'); await p.waitForTimeout(500); i = await named(); }
    if (i < 0) { fail('on Kronemark, the lake Kronevann has no name to click'); return; }
    const lake = p.locator('#map text.wname').nth(i);
    await lake.click(); await p.waitForTimeout(900);
    if (await h2(p) !== 'Kronevann') fail(`clicking Kronevann's name on the map opened "${await h2(p)}"`);
    await shot(p, 'kronevann_open');
    const url2 = await address(p), q2 = await freshTab(p, url2);
    if (await h2(q2) !== 'Kronevann') fail(`the link to Kronevann (${url2.split('#')[1]}) opened "${await h2(q2)}" in a fresh tab`);
    const v1 = await p.evaluate(() => document.querySelector('#map > g').getAttribute('transform')), v2 = await q2.evaluate(() => document.querySelector('#map > g').getAttribute('transform'));
    const k = s => +((/scale\(([\d.]+)/.exec(s) || [])[1] || 0);
    if (Math.abs(k(v1) - k(v2)) > 0.05 * k(v1)) fail(`the fresh tab's map is at zoom ${k(v2).toFixed(2)}, not ${k(v1).toFixed(2)} as in the link`);
    await shot(q2, 'kronevann_fresh_tab');
    // older links: a region with no place, a place the region doesn't have, a river that only flows through it
    const base = url2.split('#')[0] + '#s=388YE%20Autumn&t=Hahnmark&r=Valasmark';
    for (const [hash, want, what] of [['', 'Valasmark', 'a link with no place'], ['&p=Nowhere', 'Valasmark', 'a link naming a place the region lacks'],
                                     ['&p=Kronevann', 'Valasmark', 'a link naming a place in another region']]) {
      const x = await freshTab(p, base + hash); if (await h2(x) !== want) fail(`${what} opened "${await h2(x)}", not ${want}`); await x.close(); }
    // a lake's name on the map opens its region under the lake's own name, which needn't be one of the region's places
    // (Tanikipari lists "The Hot Springs of Taniki"): a link to it still opens the lake
    const g = await freshTab(p, url2.split('#')[0] + '#s=388YE%20Autumn&t=Sermersuaq&r=Tanikipari&p=Hot%20Springs%20of%20Taniki');
    if (await h2(g) !== 'Hot Springs of Taniki') fail(`a link to the Hot Springs of Taniki opened "${await h2(g)}"`);
    await shot(g, 'taniki_lake_link');
  });

  await section(4, 'a link to an event keeps the season the timeline was on', async ({ open, freshTab, shot, fail }) => {
    const ev = '388YE Autumn Equinox Senate sessions';
    const p = await open(DESKTOP);
    await search(p, ev);
    if (await h2(p) !== ev) fail(`searching for the event opened "${await h2(p)}"`);
    await p.click('#prev'); await p.waitForTimeout(600);
    if (await season(p) !== '388YE Summer') fail(`after stepping back the timeline is on ${await season(p)}`);
    await shot(p, 'event_timeline_back');
    const url = await address(p), q = await freshTab(p, url);
    if (await h2(q) !== ev) fail(`the link opened "${await h2(q)}", not the event`);
    if (await season(q) !== '388YE Summer') fail(`the link (${url.split('#')[1]}) put the timeline on ${await season(q)}, not 388YE Summer`);
    if (!(await q.locator('#pbody .callout', { hasText: 'Another season' }).count())) fail('the fresh tab doesn\'t say the event is from another season');
    await shot(q, 'event_fresh_tab');
    // the same on a phone
    const ph = await open(PHONE, url);
    if (await season(ph) !== '388YE Summer') fail(`on a phone the link put the timeline on ${await season(ph)}`);
    if (await handle(ph) !== ev) fail(`on a phone the sheet is titled "${await handle(ph)}"`);
    await sheetTo(ph, 'half'); await shot(ph, 'event_phone');
    // an older link with only the event, or a season that doesn't exist: the event's own season
    for (const [hash, what] of [[`#e=${encodeURIComponent(ev)}`, 'an event-only link'], [`#s=399YE%20Spring&e=${encodeURIComponent(ev)}`, 'a link with an unknown season']]) {
      const x = await freshTab(p, URL0 + hash);
      if (await h2(x) !== ev || await season(x) !== '388YE Autumn') fail(`${what} opened "${await h2(x)}" in ${await season(x)}, not the event in 388YE Autumn`);
      await x.close(); }
  });

  await section(5, 'summaries that failed to download load on a later visit', async ({ open, shot, fail }) => {
    // the first download of each season's summaries fails (a dropped connection); later ones work
    const asked = {};
    const ctxOpts = { ...DESKTOP };
    const p = await open(ctxOpts, 'about:blank');
    await p.route('**/summaries/s*.json', route => { const u = route.request().url().split('/').pop(); asked[u] = (asked[u] || 0) + 1;
      return asked[u] === 1 ? route.abort('internetdisconnected') : route.continue(); });
    await p.goto(URL0); await p.waitForLoadState('networkidle');
    const S = await p.evaluate(() => window.__ATLAS__.seasons), at = S.indexOf(await season(p)), file = `s${at}.json`;
    if (asked[file]) fail('season details requested with Events closed');
    await fold(p, 'Events (');
    await p.waitForTimeout(3000);
    if (asked[file] !== 1) fail(`after the first download of ${S[at]}'s summaries failed, it was asked for ${asked[file] || 0} times in 3 seconds (once expected: no retrying in a loop)`);
    const more = () => p.locator('#pbody .ev details.more').count();
    if (await more()) fail('the summaries failed to download, yet the events have "Read more"');
    await shot(p, 'failed_download');
    // the reader goes back a season and returns, a few seconds later
    await p.click('#prev'); await p.waitForTimeout(1000); await p.click('#next'); await p.waitForTimeout(1500);
    if ((asked[file] || 0) < 2) fail(`returning to ${S[at]} didn't ask for its summaries again`);
    if (!(await more())) fail(`returning to ${S[at]}, its events still have no "Read more" (the fuller text)`);
    else { const m = p.locator('#pbody .ev details.more > summary').first(); await m.scrollIntoViewIfNeeded(); await m.click(); await p.waitForTimeout(300); }
    await shot(p, 'loaded_on_return');
  });

  await section(6, 'with every event type off, the season still has its events', async ({ open, shot, fail }) => {
    for (const opts of [DESKTOP, PHONE]) {
      const p = await open(opts), where = opts === PHONE ? 'phone' : 'desktop';
      await sheetTo(p, 'full');
      const s = await season(p), total = +(/(\d+) located event/.exec(await p.locator('#now small').textContent()) || [])[1];
      await fold(p, 'Events (');
      const chips = p.locator('#pbody .chips button');
      for (let i = 0; i < await chips.count(); i++) { const c = chips.nth(i); if (await c.getAttribute('aria-pressed') === 'true') { await c.scrollIntoViewIfNeeded(); await tap(p, c); await p.waitForTimeout(250); } }
      const body = await p.locator('#pbody').innerText();
      if (!new RegExp(`\\b${total} located events? this season`).test(body)) fail(`${where}: with every type off the overview no longer says ${s} has ${total} located events (${(/\d+ located events?[^.]*/.exec(body) || [''])[0]})`);
      if (/No events recorded this season/.test(body)) fail(`${where}: with every type off it says "No events recorded this season", though ${s} has ${total}`);
      if (!/No events match these filters/.test(body)) fail(`${where}: with every type off it doesn't say no events match the filters`);
      const reset = p.locator('#pbody button', { hasText: 'Reset filters' });
      await shot(p, `${where}_all_types_off`);
      if (!(await reset.count())) { fail(`${where}: no Reset filters button`); continue; }
      await reset.scrollIntoViewIfNeeded(); await tap(p, reset); await p.waitForTimeout(400);
      const on = await p.locator('#pbody .chips button[aria-pressed="true"]').count(), all = await chips.count();
      if (on !== all) fail(`${where}: Reset filters left ${all - on} event types off`);
      const evs = await p.locator('#pbody details[open] .ev').count();
      if (evs !== total) fail(`${where}: after Reset filters the Events fold lists ${evs} events, not ${total}`);
      await shot(p, `${where}_reset`);
    }
    // a season with no events at all (none in the data yet: 388YE Winter's one event is moved to Autumn for this check)
    const p = await open(DESKTOP, URL0 + '#s=388YE%20Winter', () => { let v; Object.defineProperty(window, '__ATLAS__', { configurable: true, get: () => v,
      set: x => { const w = x.seasons.indexOf('388YE Winter'); x.events.forEach(e => { if (e.s === w) e.s = w - 1; }); v = x; } }); });
    await fold(p, 'Events (');
    const body = await p.locator('#pbody').innerText();
    if (!/No events recorded this season/.test(body)) fail('a season with no events doesn\'t say "No events recorded this season"');
    if (/No events match these filters/.test(body) || await p.locator('#pbody button', { hasText: 'Reset filters' }).count()) fail('a season with no events offers to reset the filters, as if they hid some');
    if (!/\b0 located events this season/.test(body)) fail('a season with no events doesn\'t say it has 0 located events');
    await shot(p, 'empty_season');
  });

  await section(7, 'reloading keeps the tab that was open', async ({ open, shot, fail }) => {
    const ev = 'Construct Botanical Gardens of First Voice Glade';
    for (const opts of [DESKTOP, PHONE]) {
      const where = opts === PHONE ? 'phone' : 'desktop';
      for (const [tab, title] of [['Earlier history', 'Before 376YE Winter'], ['Nations', /^Nations in /]]) {
        const p = await open(opts);
        await search(p, ev); await sheetTo(p, 'half');
        if (await h2(p) !== ev) fail(`${where}: searching opened "${await h2(p)}"`);
        await tap(p, p.locator('.tabs button', { hasText: tab })); await p.waitForTimeout(600);
        const want = async (x, when) => { const got = await h2(x);
          if (!(title instanceof RegExp ? title.test(got) : got === title)) fail(`${where}: ${when} the panel shows "${got}", not the ${tab} tab`);
          if (await selected(x) !== tab) fail(`${where}: ${when} the selected tab is "${await selected(x)}", not ${tab}`); };
        await want(p, `after clicking ${tab}`);
        const url = await address(p); await p.reload(); await p.waitForLoadState('networkidle'); await p.waitForTimeout(1200);
        if (where === 'phone') { if (!(await handle(p)).startsWith(tab === 'Nations' ? 'Nations in' : 'Earlier history')) fail(`phone: after reloading the sheet is titled "${await handle(p)}"`); await sheetTo(p, 'half'); }
        await want(p, `after reloading ${url.split('#')[1]}`);
        await shot(p, `${where}_${tab.split(' ')[0].toLowerCase()}_reloaded`);
        // the event is still behind the Info tab, as before reloading
        await tap(p, p.locator('#tab-place')); await p.waitForTimeout(600);
        if (await h2(p) !== ev) fail(`${where}: after reloading, the Info tab shows "${await h2(p)}", not the event that was open`);
      }
    }
    // a nation picked in the Nations tab: reloading keeps the tab and the nation
    const p = await open(DESKTOP);
    await p.click('#tab-holders'); await p.waitForTimeout(400);
    await p.locator('#pbody .legend button.row', { hasText: 'Wintermark' }).click(); await p.waitForTimeout(900);
    await address(p); await p.reload(); await p.waitForLoadState('networkidle'); await p.waitForTimeout(1200);
    if (await selected(p) !== 'Nations') fail(`after reloading a nation picked in the Nations tab, the selected tab is "${await selected(p)}"`);
    if (!(await p.locator('#pbody .legend button.row[aria-pressed="true"]', { hasText: 'Wintermark' }).count())) fail('after reloading, Wintermark is no longer picked in the Nations tab');
    await shot(p, 'nations_tab_pick_reloaded');
    // an older link with an event and no tab opens the event
    const x = await open(DESKTOP, URL0 + '#s=388YE%20Autumn&e=' + encodeURIComponent(ev));
    if (await h2(x) !== ev || await selected(x) !== 'Event') fail(`an event link with no tab opened "${await h2(x)}" in the "${await selected(x)}" tab`);
  });

  await section(8, 'search finds towns, landmarks, rivers and lakes', async ({ open, shot, fail }) => {
    const results = p => p.locator('#results button').evaluateAll(bs => bs.map(b => [b.firstChild.textContent, b.querySelector('small').textContent]));
    for (const opts of [DESKTOP, PHONE]) {
      const p = await open(opts), where = opts === PHONE ? 'phone' : 'desktop';
      if (isPhone(p)) { await p.tap('#ph-search'); await p.waitForTimeout(200); }
      // typed, then picked with the keyboard: ↓ then Enter
      await p.locator('#q').fill('Valashal'); await p.waitForTimeout(500);
      const r = await results(p);
      if (!r.length || r[0][0] !== 'Valashal' || !/Valasmark, Hahnmark/.test(r[0][1])) fail(`${where}: searching "Valashal" lists ${JSON.stringify(r) || 'nothing'}, not Valashal in Valasmark, Hahnmark first`);
      await shot(p, `${where}_valashal_results`);
      await p.keyboard.press('ArrowDown'); await p.keyboard.press('Enter'); await p.waitForTimeout(1100);
      await sheetTo(p, 'half');
      if (await h2(p) !== 'Valashal') fail(`${where}: ↓ Enter on Valashal opened "${await h2(p)}"`);
      else if (!/Valasmark, Hahnmark/.test(await crumbs(p))) fail(`${where}: Valashal's page doesn't say where it is: ${await crumbs(p)}`);
      if (!(await outlined(p))) fail(`${where}: Valashal's region isn't outlined on the map`);
      await shot(p, `${where}_valashal_opened`);
      if (isPhone(p)) await sheetTo(p, 'closed');
      // Kronevann is a lake and a landmark: listed once
      if (isPhone(p)) { await p.tap('#ph-search'); await p.waitForTimeout(200); }
      await p.locator('#q').fill('Kronevann'); await p.waitForTimeout(500);
      const k = (await results(p)).filter(x => x[0] === 'Kronevann');
      if (k.length !== 1 || !/Kronemark, Hahnmark/.test(k[0][1])) fail(`${where}: searching "Kronevann" lists ${JSON.stringify(k)}, not Kronevann in Kronemark, Hahnmark once`);
      if (!k.length) continue;
      await tap(p, p.locator('#results button', { hasText: 'Kronevann' }).first()); await p.waitForTimeout(1100); await sheetTo(p, 'half');
      if (await h2(p) !== 'Kronevann') fail(`${where}: picking Kronevann opened "${await h2(p)}"`);
      await shot(p, `${where}_kronevann_opened`);
      if (isPhone(p)) await sheetTo(p, 'closed');
    }
    const p = await open(DESKTOP);
    // a name in three places: each listed with its own region and territory, and each opens its own
    await p.locator('#q').fill('Couros'); await p.waitForTimeout(500);
    const c = (await results(p)).filter(x => x[0] === 'Couros');
    if (c.length !== 3 || new Set(c.map(x => x[1])).size !== 3) fail(`"Couros" lists ${JSON.stringify(c)}, not three Couros each in its own region`);
    await shot(p, 'couros_results');
    const nec = p.locator('#results button', { hasText: 'Coursmouth, Necropolis' }).first();
    if (await nec.count()) { await nec.click(); await p.waitForTimeout(1100);
      if (await h2(p) !== 'Couros' || !/Coursmouth, Necropolis/.test(await crumbs(p))) fail(`Couros in Coursmouth opened "${await h2(p)}" (${await crumbs(p)})`);
      await shot(p, 'couros_coursmouth'); }
    // a river with two names (the River of Sighs in Withy, the Gancio in Greenfalls): each listed once, where it runs
    for (const [n, at] of [['Gancio', 'Greenfalls, Miaren'], ['River of Sighs', 'Withy, Astolat']]) {
      await p.locator('#q').fill(n); await p.waitForTimeout(500);
      const g = (await results(p)).filter(x => x[0] === n);
      if (g.length !== 1 || !g[0][1].endsWith(at)) fail(`"${n}" lists ${JSON.stringify(g)}, not ${n} in ${at} once`); }
    await p.locator('#q').fill('Gancio'); await p.waitForTimeout(500);
    const gw = p.locator('#results button', { hasText: 'Greenfalls, Miaren' }).first();
    if (await gw.count()) { await gw.click(); await p.waitForTimeout(1100);
      if (await h2(p) !== 'Gancio' || !/Greenfalls, Miaren/.test(await crumbs(p))) fail(`the Gancio in Greenfalls opened "${await h2(p)}" (${await crumbs(p)})`);
      await shot(p, 'gancio_river'); }
    // a lake whose place has "The" in front: listed once, under its place's name
    await p.locator('#q').fill('Hot Springs'); await p.waitForTimeout(500);
    const hs = (await results(p)).filter(x => /Hot Springs of Taniki/.test(x[0]));
    if (hs.length !== 1 || hs[0][0] !== 'The Hot Springs of Taniki' || !/Tanikipari, Sermersuaq/.test(hs[0][1]))
      fail(`"Hot Springs" lists ${JSON.stringify(hs)}, not The Hot Springs of Taniki once`);
    // an exact name still comes first, a territory before a town of the same name, and ↓ ↓ Enter picks the second
    await p.locator('#q').fill('Bastion'); await p.waitForTimeout(500);
    const bs = await results(p);
    if (!bs.length || bs[0][0] !== 'Bastion' || bs[0][1] !== 'Territory') fail(`"Bastion" lists ${JSON.stringify(bs.slice(0, 3))} first, not the territory`);
    await p.keyboard.press('ArrowDown'); await p.keyboard.press('ArrowDown'); await p.keyboard.press('Enter'); await p.waitForTimeout(1100);
    const where2 = bs.length > 1 && (/ in (.+)$/.exec(bs[1][1]) || [])[1];  // a town's result says where it is, and so must its page
    if (bs.length > 1 && (await h2(p) !== bs[1][0] || where2 && !(await crumbs(p)).includes(where2)))
      fail(`↓ ↓ Enter on "Bastion" opened "${await h2(p)}" (${await crumbs(p)}), not the second result: ${bs[1].join(', ')}`);
    await shot(p, 'bastion_second_result');
  });

  await section(9, 'switching an event type with the keyboard keeps focus on it', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP);
    await fold(p, 'Events (');
    const focused = () => p.evaluate(() => { const a = document.activeElement, c = a && a.closest('.chips');
      return { chip: !!c, text: a ? a.textContent : '', i: c ? [...c.children].indexOf(a) : -1, pressed: a && a.getAttribute('aria-pressed'), ring: !!(a && a.matches(':focus-visible')), tag: a ? a.tagName : '' }; });
    // Tab from the Events heading to the Other switch
    await p.locator('#pbody details > summary', { hasText: 'Events (' }).first().focus();
    for (let i = 0; i < 40 && (await focused()).text !== 'Other'; i++) await p.keyboard.press('Tab');
    const f0 = await focused();
    if (f0.text !== 'Other' || !f0.chip) { fail('Tab never reached the Other switch'); return; }
    const y0 = await p.locator('#pbody .chips button', { hasText: 'Other' }).boundingBox();
    for (const key of ['Space', 'Enter']) {
      await p.keyboard.press(key); await p.waitForTimeout(400);
      const f = await focused();
      if (f.text !== 'Other' || !f.chip) fail(`after ${key} on Other, focus is on ${f.tag} "${f.text.slice(0, 30)}", not the Other switch`);
      else if (f.pressed !== (key === 'Space' ? 'false' : 'true')) fail(`${key} on Other left it ${f.pressed === 'true' ? 'on' : 'off'}`);
      else if (!f.ring) fail(`after ${key}, the Other switch has focus but no focus ring`);
      await shot(p, `after_${key.toLowerCase()}`);
    }
    const y1 = await p.locator('#pbody .chips button', { hasText: 'Other' }).boundingBox();
    if (Math.abs(y1.y - y0.y) > 30) fail(`the panel jumped: Other moved from y ${Math.round(y0.y)} to ${Math.round(y1.y)}`);
    // the keyboard carries on from there: Shift+Tab is the switch before, Tab comes back
    await p.keyboard.press('Shift+Tab'); const prev = await focused();
    if (!prev.chip || prev.i !== f0.i - 1) fail(`Shift+Tab from Other went to ${prev.tag} "${prev.text.slice(0, 30)}", not the switch before it`);
    await p.keyboard.press('Tab'); if ((await focused()).text !== 'Other') fail('Tab from the switch before Other didn\'t come back to Other');
    // a mouse click switches it too, without a focus ring appearing
    await p.locator('#pbody .chips button', { hasText: 'Senate motion' }).click(); await p.waitForTimeout(400);
    const fm = await focused();
    if (await p.locator('#pbody .chips button', { hasText: 'Senate motion' }).getAttribute('aria-pressed') !== 'false') fail('clicking Senate motion didn\'t switch it off');
    if (fm.ring) fail('after a mouse click the switch shows a focus ring');
    await shot(p, 'after_click');
    // and on a place's page, the same
    await search(p, 'Bregasland', 'Territory'); await fold(p, 'Events (');
    const pc = p.locator('#pbody .chips[data-set="now"] button').last();
    if (await pc.count()) { await pc.focus(); const t = await pc.textContent(); await p.keyboard.press('Space'); await p.waitForTimeout(400);
      const f = await focused(); if (f.text !== t || !f.chip) fail(`on Bregasland's page, Space on ${t} moved focus to ${f.tag} "${f.text.slice(0, 30)}"`);
      await shot(p, 'place_page_after_space'); }
  });

  await section(10, 'the Great Sinkhole, picked after an event, is what the sheet and link name', async ({ open, freshTab, shot, fail }) => {
    const ev = 'Construct Botanical Gardens of First Voice Glade';
    for (const opts of [PHONE, DESKTOP]) {
      const p = await open(opts), where = opts === PHONE ? 'phone' : 'desktop';
      await search(p, ev);
      await sheetTo(p, 'closed');  // the map in view
      // zoomed in until the pit is big enough to tap
      const pit = p.locator('#map path.pit');
      for (let i = 0; i < 6 && (await pit.boundingBox() || { width: 0 }).width < 24; i++) { await tap(p, p.locator('#zin')); await p.waitForTimeout(400); }
      const bx = await pit.boundingBox();
      const hit = await p.evaluate(([x, y]) => (document.elementFromPoint(x, y) || {}).classList?.contains('pit'), [bx.x + bx.width / 2, bx.y + bx.height / 2]);
      if (!hit) { fail(`${where}: the Great Sinkhole can't be tapped: something lies over it`); continue; }
      isPhone(p) ? await p.touchscreen.tap(bx.x + bx.width / 2, bx.y + bx.height / 2) : await p.mouse.click(bx.x + bx.width / 2, bx.y + bx.height / 2);
      await p.waitForTimeout(800);
      if (isPhone(p) && await handle(p) !== 'The Great Sinkhole') fail(`phone: after tapping the Great Sinkhole the sheet is titled "${await handle(p)}"`);
      await shot(p, `${where}_sinkhole_picked`);
      const url = await address(p);
      if (url.includes('e=')) fail(`${where}: the address still names the event: ${url.split('#')[1]}`);
      await sheetTo(p, 'half');
      if (await h2(p) !== 'The Great Sinkhole') fail(`${where}: the panel shows "${await h2(p)}"`);
      const q = await freshTab(p, url);
      if (isPhone(q) && await handle(q) !== 'The Great Sinkhole') fail(`phone: the link opened with the sheet titled "${await handle(q)}"`);
      await sheetTo(q, 'half');
      if (await h2(q) !== 'The Great Sinkhole') fail(`${where}: the link (${url.split('#')[1]}) opened "${await h2(q)}" in a fresh tab`);
      await shot(q, `${where}_sinkhole_fresh_tab`);
    }
    // a link naming a feature there isn't: the season overview, as before
    const p = await open(DESKTOP, URL0 + '#s=388YE%20Autumn&f=The%20Bottomless%20Pit');
    if (await h2(p) !== '388YE Autumn') fail(`a link to an unknown feature opened "${await h2(p)}"`);
  });

  await section(11, 'the Play button says what it does', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP), cdp = await p.context().newCDPSession(p);
    // the name assistive technology hears, from Chromium's accessibility tree
    const heard = async () => { const { root } = await cdp.send('DOM.getDocument'); const { nodeId } = await cdp.send('DOM.querySelector', { nodeId: root.nodeId, selector: '#play' });
      const { nodes } = await cdp.send('Accessibility.getPartialAXTree', { nodeId, fetchRelatives: false }); return (nodes[0].name || {}).value; };
    const seen = () => p.locator('#play').innerText().then(x => x.replace(/[^A-Za-z]/g, ''));
    const check = async (when, want) => { const [a, v] = [await heard(), await seen()];
      if (a !== want) fail(`${when}: the button is announced as "${a}", not "${want}"`);
      if (v !== want) fail(`${when}: the button reads "${v}", not "${want}"`); };
    await check('before playing', 'Play');
    await p.click('#play'); await p.waitForTimeout(300); await check('while playing', 'Pause'); await shot(p, 'playing');
    await p.click('#play'); await p.waitForTimeout(300); await check('paused by hand', 'Play');
    // played to the end: the last season but one, then Play, and it stops by itself
    const S = await p.evaluate(() => window.__ATLAS__.seasons);
    for (let i = 0; i < S.length && await season(p) !== S[S.length - 1]; i++) { await p.click('#next'); await p.waitForTimeout(100); }
    await p.click('#prev'); await p.waitForTimeout(200);
    await p.click('#play'); await p.waitForTimeout(400); await check('playing the last seasons', 'Pause');
    await p.waitForTimeout(2600);
    if (await season(p) !== S[S.length - 1]) fail(`playing from the last season but one ended on ${await season(p)}`);
    await check('stopped at the last season', 'Play'); await shot(p, 'stopped_at_end');
  });

  await b.close();
  fs.writeFileSync(`${OUT}/report.json`, JSON.stringify(report, null, 1));
  const bad = Object.values(report).reduce((k, r) => k + r.problems.length, 0), shots = Object.values(report).reduce((k, r) => k + r.shots.length, 0);
  console.log(`${bad} problem(s); ${shots} screenshots in ${OUT}. Now read every one.`);
  process.exit(bad ? 1 : 0);
})();
