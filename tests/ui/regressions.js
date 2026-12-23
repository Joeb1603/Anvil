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
// and from the top-to-bottom check of December 2026:
//   #101 search forgives a typo and word order, finds seasons and battles, and Enter opens the likeliest place
//   #102 an upright tablet gets the phone's layout, with room for the map
//   #103 a map that can't download says so and offers another try; a summary that failed is fetched again by itself
//   #104 ◀ and ▶ are off at the first and last season
//   #105 on a slow phone, stepping quickly through seasons still redraws the map as it goes, and settles
//   #106 names on the map stay sharp after opening one place, then another
//   #107 a trackpad's small movements zoom a little, a wheel's notch zooms one step, sideways scrolling does nothing
//   #108 the tabs keep their place, and the arrow keys move between them
//   #109 the key only explains marks the season has
//   #110 a place picked with the sheet closed isn't left behind it when the sheet opens
//   #111 nothing follows the mouse while the map is dragged, and the pointer's label comes back after
//   #112 a nation picked, in the panel or on a card, has one outline round its lands, not one round each region
//   #113 lands the wiki gives no regions keep their name and event count among region names
//   #114 an event isn't listed, lit or counted at a place its page never names
//   #115 "the Barrens" in a sentence links to The Barrens; a hall that shares a territory's name doesn't link to it
//   #116 a phone turned sideways: opening the sheet to its fullest leaves the place picked in view
//   #117 a river with two names shows each on its own stretch, and each opens its own page
//   #118 a fight card's result keeps its whole outline when it wraps onto a line of its own
//   #119 on a phone with the sheet half open: a nation found by search, an event's places, and the whole map (the home
//        button) sit in the part of the map that shows; + zooms on its middle; turning the phone keeps the view
//   #120 a place found by search from the Nations tab opens on the bright map, not the nation's faded one
//   #121 with one region picked, the armies-sent dots fade on the rest of its territory
//   #122 a region's card doesn't call it outside the Empire when the Empire holds it; no "0 regions in 0 territories"
//   #123 a small enclave inside a nation's outline keeps its colour
//   #125 land no one holds isn't called a power; a picked region's event count isn't drawn over its territory's; the
//        lines in a card aren't hard against what's above them
//   #126 on a phone, a tap on an event count opens its own nation, not the one whose count sits beside it
//   #124 the Nations key by touch: rows at least 24px tall, and on a phone its last row scrolls clear of the info sheet
// and from the round of small faults after it:
//   #127 a phone's Back closes the last thing opened (menus, key, season list, cards, places, the sheet), one press each,
//        and leaves the page only when nothing it opened is left; closing things on the page leaves no dead presses
//   #128 a card opened with the phone sideways, then the phone turned upright and the card left: the map is still in view
//   #129 a fight lights up, and is listed under, the territory it was in, not a neighbour its place text mentions
//   #130 in the dark theme, names on the vallorn's land and on the lands beyond the Empire stand out
//   #131 land the Empire holds without a nation isn't called an Imperial nation
// and from the last known small faults:
//   #132 after a pinch, what's on screen is sharp before the part of the map beyond the screen is drawn, and the picture
//        in use is never left as that first one
//   #133 each nation's event count is on its own land, every season, on a phone and a computer
//   #134 on a computer, the key's rows and the count numbers are big enough to read
//   #135 going Back to a place whose page was left for one far off brings the map back to it too
//   #12  the quick repack of the summaries is tests/repack.py
//   #13  a phone's closed sheet isn't built until it opens, and then says the same as one built at once
//   #14  summaries that arrive late change the text, not the map, and leave the reader's place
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
    const open = async (opts, url = URL0, init) => { const ctx = await b.newContext({ reducedMotion: 'reduce', ...opts }); ctxs.push(ctx);
      if (init) await ctx.addInitScript(init);
      const p = await ctx.newPage(); watch(p); await go(p, url); return p; };
    const watch = p => p.on('pageerror', e => fail(`page error: ${e.message}`));
    const go = async (p, url) => { await p.goto(url); await p.waitForLoadState('networkidle', { timeout: 6000 }).catch(() => {}); await p.waitForTimeout(1200); };
    // a fresh tab in the same browser, opened on an address copied from another
    const freshTab = async (from, url) => { const p = await from.context().newPage(); watch(p); await go(p, url); return p; };
    const shot = async (p, what) => { const f = `${OUT}/${issue}_${String(++n).padStart(2, '0')}_${what}.png`; await p.screenshot({ path: f }); r.shots.push(f); };
    try { await body({ open, freshTab, shot, fail }); } catch (e) { fail(`stopped: ${e.message.split('\n')[0]}`); }
    for (const c of ctxs) await c.close();
    console.log(`#${issue} ${title}: ${r.problems.length ? r.problems.length + ' problem(s)\n' + r.problems.map(x => '    ' + x).join('\n') : 'ok'}`);
  };
  // what a person sees
  const isPhone = p => p.viewportSize().width < 700 || p.viewportSize().height < 500;  // (sideways too)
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

  // the same tab on another place's address
  const go2 = async (p, s, t) => { await p.evaluate(h => { location.hash = h; }, `#s=${encodeURIComponent(s)}&t=${encodeURIComponent(t)}`); await p.waitForTimeout(1300); };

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
    await p.goto(URL0); await p.waitForLoadState('networkidle', { timeout: 6000 }).catch(() => {});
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
      const s = await season(p), total = +(/(\d+) events? on the map/.exec(await p.locator('#now small').textContent()) || [])[1];
      await fold(p, 'Events (');
      const chips = p.locator('#pbody .chips button');
      for (let i = 0; i < await chips.count(); i++) { const c = chips.nth(i); if (await c.getAttribute('aria-pressed') === 'true') { await c.scrollIntoViewIfNeeded(); await tap(p, c); await p.waitForTimeout(250); } }
      const body = await p.locator('#pbody').innerText();
      if (!new RegExp(`\\b${total} events? on the map this season`).test(body)) fail(`${where}: with every type off the overview no longer says ${s} has ${total} located events (${(/\d+ located events?[^.]*/.exec(body) || [''])[0]})`);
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
    if (!/\b0 events on the map this season/.test(body)) fail('a season with no events doesn\'t say it has 0 events');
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
        const want = async (x, when) => { const got = where === 'phone' && tab === 'Nations' ? await handle(x) : await h2(x);  // (on a phone the sheet's own title says it)
          if (!(title instanceof RegExp ? title.test(got) : got === title)) fail(`${where}: ${when} the panel shows "${got}", not the ${tab} tab`);
          if (await selected(x) !== tab) fail(`${where}: ${when} the selected tab is "${await selected(x)}", not ${tab}`); };
        await want(p, `after clicking ${tab}`);
        const url = await address(p); await p.reload(); await p.waitForLoadState('networkidle', { timeout: 6000 }).catch(() => {}); await p.waitForTimeout(1200);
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
    await address(p); await p.reload(); await p.waitForLoadState('networkidle', { timeout: 6000 }).catch(() => {}); await p.waitForTimeout(1200);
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

  await section(101, 'search forgives, and finds seasons and battles', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP);
    const results = async q => { await p.locator('#q').fill(q); await p.waitForTimeout(400); return p.locator('#results button').allInnerTexts(); };
    for (const [q, want] of [['Mourwold', 'Mournwold'], ['spring 384', '384YE Spring'], ['Autumn 385', '385YE Autumn'], ['Sinkhole Great', 'The Great Sinkhole'],
                             ['Jarl Idunn', 'Defeat Jarl Idunn'], ['bregas', 'Bregasland']]) {
      const got = await results(q); if (!got.slice(0, 5).some(x => x.includes(want))) fail(`searching "${q}" doesn't offer ${want}: ${got.slice(0, 5).join(' / ').replace(/\n/g, ', ') || 'nothing'}`); }
    await shot(p, 'search');
    for (const [q, want] of [['hol', 'Holberg'], ['navarr', 'Navarr'], ['the league', 'The League']]) {
      await results(q); await p.keyboard.press('Enter'); await p.waitForTimeout(900);
      if (await h2(p) !== want) fail(`"${q}" and Enter opened "${await h2(p)}", not ${want}`); }
    const none = await results('xyzzy'); const says = await p.locator('#results').innerText();
    if (none.length || !/no|nothing/i.test(says)) fail(`a search with no matches says "${says}"`);
  });

  await section(102, 'an upright tablet has room for the map', async ({ open, shot, fail }) => {
    for (const [w, h] of [[768, 1024], [820, 1180]]) {
      const p = await open({ viewport: { width: w, height: h }, hasTouch: true, isMobile: true });
      const m = await p.locator('#map').boundingBox(); await shot(p, `tablet_${w}`);
      if (m.width < w * 0.9 || m.height < h * 0.6) fail(`${w}×${h}: the map is only ${Math.round(m.width)}×${Math.round(m.height)}`);
      const over = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth); if (over > 0) fail(`${w}×${h}: the page scrolls ${over}px sideways`);
    }
  });

  await section(103, 'failed downloads are explained and tried again', async ({ open, shot, fail }) => {
    const p = await open(PHONE);
    // the page carries its own data on the site and fetches it in the private copy: this is the second, with no data to fetch
    await p.context().route(/index\.html/, async r => { const a = await r.fetch(); r.fulfill({ response: a, body: (await a.text()).replace('window.__ATLAS__ ? Promise', 'false ? Promise') }); });
    await p.context().route(/data\.json/, r => r.abort()); await p.reload(); await p.waitForTimeout(1500);
    const says = await p.locator('#loading').innerText().catch(() => '(nothing)'); await shot(p, 'no_data');
    if (!/could not be loaded/.test(says)) fail(`with no data the page says "${says}"`);
    await p.context().unroute(/data\.json/); await p.getByRole('button', { name: 'Try again' }).tap(); await p.waitForTimeout(2500);
    if (await p.locator('#loading').count()) fail('Try again didn\'t bring the map back');
    // every written summary fails the first time only
    const seen = {}; const q = await open(DESKTOP);
    await q.context().route(/summaries|battles\.json/, r => { const u = r.request().url().split('/').pop().split('?')[0]; seen[u] = (seen[u] || 0) + 1; return seen[u] === 1 ? r.abort() : r.continue(); });
    await q.goto(URL0 + '#s=388YE%20Summer&t=Mournwold'); await q.reload(); await q.waitForTimeout(4500);
    const once = Object.entries(seen).filter(([u, n]) => n < 2 && !/^\d/.test(u)).map(([u]) => u); if (once.length) fail(`not asked for again after failing: ${once.join(', ')}`);
    if (!(await q.locator('#pbody .psum, #pbody .overview, #pbody p').first().innerText()).trim()) fail('the summary didn\'t appear once it downloaded');
    await shot(q, 'recovered');
  });

  await section(104, 'the season arrows stop at the ends', async ({ open, shot, fail }) => {
    for (const [opts, where] of [[DESKTOP, 'desktop'], [PHONE, 'phone']]) {
      const p = await open(opts), S = await p.evaluate(() => window.__ATLAS__.seasons);
      if (await season(p) === S[S.length - 1] && !(await p.locator('#next').isDisabled())) fail(`${where}: ▶ can be pressed at the last season`);
      const q = await open(opts, URL0 + `#s=${encodeURIComponent(S[0])}`); await shot(q, `${where}_first`);
      if (!(await q.locator('#prev').isDisabled())) fail(`${where}: ◀ can be pressed at the first season`);
      await tap(q, q.locator('#next')); await q.waitForTimeout(500);
      if (await q.locator('#prev').isDisabled()) fail(`${where}: ◀ stays off after moving on from the first season`);
    }
  });

  await section(105, 'quick season steps on a slow phone redraw the map', async ({ open, shot, fail }) => {
    const p = await open(PHONE), cdp = await p.context().newCDPSession(p); await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 }); await p.waitForTimeout(2500);
    for (const zoomed of [false, true]) {
      if (zoomed) { for (let i = 0; i < 4; i++) await p.tap('#zin'); await p.waitForTimeout(5000); }
      await p.evaluate(() => { window.__n = 0; (window.__mo = new MutationObserver(r => { for (const x of r) for (const a of x.addedNodes) if (a.tagName === 'CANVAS') window.__n++; })).observe(document.querySelector('.bake'), { childList: true }); });
      const t0 = Date.now(); for (let i = 0; i < 10; i++) { await p.tap('#prev'); await p.waitForTimeout(Math.max(0, (i + 1) * 500 - (Date.now() - t0))); }
      const n = await p.evaluate(() => { window.__mo.disconnect(); return window.__n; });
      if (n < 3) fail(`${zoomed ? 'zoomed in' : 'whole map'}: ten steps, half a second apart, drew ${n} new picture(s) of the map`);
      const settled = await p.waitForFunction(() => document.querySelector('.bake').dataset.ready === '1', null, { timeout: 15000 }).then(() => true, () => false);
      if (!settled) fail(`${zoomed ? 'zoomed in' : 'whole map'}: the map hadn't finished drawing 15 seconds after the last step`);
      await shot(p, zoomed ? 'steps_zoomed' : 'steps_home');
    }
  });

  await section(106, 'names stay sharp', async ({ open, freshTab, shot, fail }) => {
    // how hard the edges of a name are, from the screenshot itself: the browser can leave text soft without a word
    const p = await open(DESKTOP), u = await freshTab(p, 'about:blank');
    // the hardest-edged of the place names in the middle of the map (small or slanted names measure lower)
    const sharp = async page => { const boxes = await page.evaluate(() => [...document.querySelectorAll('#map text')].filter(e => e.checkVisibility() && +getComputedStyle(e).opacity > 0.5).map(e => e.getBoundingClientRect())
        .filter(r => r.width > 30 && r.left > 260 && r.right < 860 && r.top > 160 && r.bottom < 760).sort((a, b) => b.height - a.height).slice(0, 6)
        .map(r => ({ x: Math.round(r.x - 4), y: Math.round(r.y - 2), width: Math.round(r.width + 8), height: Math.round(r.height + 4) })));
      // cut from one picture of the whole page: a picture of the name alone makes the browser draw it afresh, and sharp
      const page64 = (await page.screenshot()).toString('base64');
      let best = -1; for (const box of boxes) best = Math.max(best, await u.evaluate(async ([d, B]) => { const i = new Image(); i.src = 'data:image/png;base64,' + d; await i.decode(); const c = document.createElement('canvas'); c.width = B.width; c.height = B.height; const x = c.getContext('2d'); x.drawImage(i, -B.x, -B.y);
        const D = x.getImageData(0, 0, c.width, c.height).data, g = []; for (let y = 0; y < c.height; y++) for (let k = 1; k < c.width; k++) { const a = (y * c.width + k) * 4; g.push(Math.abs(D[a] - D[a - 4])); }
        g.sort((a, b) => b - a); return Math.round(g.slice(0, 200).reduce((a, b) => a + b) / 200); }, [page64, box]));
      return best; };
    // with the map's usual movements and a slower computer: that, in a window this size, is when the browser kept a soft picture of the names
    const q = await open({ viewport: { width: 1366, height: 800 }, reducedMotion: 'no-preference' }), cdp = await q.context().newCDPSession(q); await cdp.send('Emulation.setCPUThrottlingRate', { rate: 3 });
    for (const [first, then] of [['Mitwold', 'Mournwold'], ['Holberg', 'Mitwold']]) {
      for (const [name, wait] of [[first, 700], [then, 4000]]) { await q.goto('about:blank'); await q.goto(URL0 + `#s=388YE%20Summer&t=${name}`); await q.waitForTimeout(wait); }
      const v = await sharp(q); await shot(q, `sharp_${then}`); if (v < 0) fail(`${then}: no name to measure`); else if (v < 120) fail(`names near ${then}, opened after ${first}, are drawn soft (${v}; sharp text measures about 168)`);
      await q.mouse.move(420, 420); await q.mouse.down(); await q.mouse.move(520, 470, { steps: 8 }); await q.mouse.up(); await q.waitForTimeout(1800);
      const w = await sharp(q); if (w >= 0 && w < 120) fail(`names near ${then} are soft after a drag (${w})`);
    }
  });

  await section(107, 'a trackpad zooms gently, a wheel a step at a time', async ({ open, fail }) => {
    const p = await open(DESKTOP), k = () => p.evaluate(() => +((/scale\(([\d.]+)/.exec(document.querySelector('#map > g').getAttribute('transform')) || [])[1] || 1));
    await p.mouse.move(500, 400); const a = await k(); for (let i = 0; i < 12; i++) await p.mouse.wheel(0, -4); await p.waitForTimeout(500); const c = await k();
    if (!(c > a && c < a * 1.4)) fail(`twelve small trackpad movements zoom from ${a} to ${c}`);
    await p.mouse.wheel(60, 0); await p.waitForTimeout(400); if (await k() !== c) fail('scrolling sideways zooms the map');
    await p.mouse.wheel(0, -100); await p.waitForTimeout(500); const d = (await k()) / c; if (d < 1.15 || d > 1.35) fail(`one notch of a mouse wheel zooms by ${d.toFixed(2)}, not about 1.25`);
  });

  await section(108, 'the tabs keep their place', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP, URL0 + '#s=388YE%20Autumn&t=Mournwold');
    await p.click('#tab-place'); await p.keyboard.press('ArrowRight'); const other = await selected(p);
    if (await p.locator('#tab-place').getAttribute('aria-selected') === 'true') fail('the right arrow key doesn\'t move to the next tab');
    await p.keyboard.press('ArrowLeft'); if (await h2(p) !== 'Mournwold') fail(`after a look at "${other}", the first tab shows "${await h2(p)}", not Mournwold`);
    await p.click('#tab-holders'); await p.waitForTimeout(300); await p.click('#tab-place'); await p.waitForTimeout(300);
    if (await h2(p) !== 'Mournwold') fail(`back from the Nations tab, Info shows "${await h2(p)}"`); await shot(p, 'back_on_info');
    await p.click('#tab-holders'); await p.locator('#pbody .row', { hasText: 'Varushka' }).click(); await p.waitForTimeout(600);
    for (let i = 0; i < 3; i++) { await p.click('#prev'); await p.waitForTimeout(250); }
    const seen = await p.evaluate(() => { const r = document.querySelector('#pbody .row[aria-pressed="true"]'); if (!r) return 'no row is picked'; const a = r.getBoundingClientRect(), c = document.getElementById('pbody').getBoundingClientRect(); return a.top >= c.top - 1 && a.bottom <= c.bottom + 1 ? '' : 'the picked row has scrolled away'; });
    if (seen) fail(`stepping through seasons on the Nations tab: ${seen}`);
  });

  await section(109, 'the key explains only the marks there are', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP), D = await p.evaluate(() => ({ S: window.__ATLAS__.seasons, sent: Object.keys(window.__ATLAS__.sent || {}).filter(k => Object.keys(window.__ATLAS__.sent[k]).length).map(Number) }));
    const without = D.S.findIndex((_, i) => i > 8 && !D.sent.includes(i)), withs = D.sent[D.sent.length - 1];
    for (const [i, want] of [[without, false], [withs, true]]) { if (i === undefined || i < 0) continue;
      const q = await open(DESKTOP, URL0 + `#s=${encodeURIComponent(D.S[i])}`), shown = await q.locator('.skey').isVisible(), marks = await q.evaluate(() => [...document.querySelectorAll('#map path')].some(x => /sentpat/.test(getComputedStyle(x).fill) && x.getBoundingClientRect().width > 0));
      await shot(q, `key_${want ? 'with' : 'without'}`); if (shown !== want) fail(`${D.S[i]}: the key ${shown ? 'explains' : "doesn't explain"} the armies-sent mark, but the season has ${want ? 'some' : 'none'}`);
      if (marks !== want) fail(`${D.S[i]}: armies-sent marks are ${marks ? '' : 'not '}on the map`); }
  });

  await section(110, 'the sheet doesn\'t open over the place picked', async ({ open, shot, fail }) => {
    for (const nation of ['Urizen', 'The Brass Coast']) {
      const p = await open(PHONE); await p.tap('#ph-key'); await p.waitForTimeout(300); await p.locator('#nk button', { hasText: nation }).tap(); await p.waitForTimeout(1200);
      await p.tap('#handle'); await p.waitForTimeout(1500); await shot(p, `sheet_${nation.replace(/ /g, '_')}`);
      const hid = await p.evaluate(() => { const a = document.querySelector('.selline').getBoundingClientRect(), s = document.getElementById('panel').getBoundingClientRect(); return a.height ? Math.max(0, a.bottom - s.top) / a.height : 1; });
      if (hid > 0.12) fail(`${nation}: ${Math.round(hid * 100)}% of it is behind the sheet once the sheet opens`); }
  });

  await section(111, 'dragging the map drags only the map', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP), tip = () => p.locator('#tip').isVisible();
    await p.mouse.move(520, 420); await p.waitForTimeout(400); if (!(await tip())) fail('pointing at the map shows no label');
    await p.mouse.down(); await p.mouse.move(640, 480, { steps: 8 }); await shot(p, 'mid_drag'); if (await tip()) fail('the pointer\'s label stays up during a drag');
    await p.mouse.up(); await p.waitForTimeout(900); await p.mouse.move(642, 482); await p.waitForTimeout(400); if (!(await tip())) fail('the pointer\'s label doesn\'t come back after a drag');
  });

  await section(112, 'one outline round a nation', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP), loops = c => p.evaluate(x => (document.querySelector(x).getAttribute('d') || '').split('M').length - 1, c);
    await search(p, 'Highguard', 'Highguard'); await shot(p, 'nation'); const a = await loops('.selline'); if (!a || a > 4) fail(`Highguard's lands are outlined in ${a} pieces`);
    await p.locator('#pbody .plink', { hasText: /^Urizen$/ }).first().click(); await p.waitForTimeout(900); await shot(p, 'nation_card'); const c = await loops('.peekline'); if (!c || c > 6) fail(`Urizen's card outlines its lands in ${c} pieces`);
    if (!/^Events in .* \(\d+( on its lands, \d+ elsewhere)?\)$/.test(await p.locator('#peek summary', { hasText: 'Events in' }).innerText())) fail('the card doesn\'t say how many events are on the nation\'s lands');
  });

  await section(113, 'lands without regions keep their names', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP); await p.click('#lab-regions'); await search(p, 'Shayeel'); await shot(p, 'grendel_isles');
    const seen = await p.evaluate(() => [...document.querySelectorAll('#map text')].filter(e => e.checkVisibility()).map(e => e.textContent));
    for (const n of ['Shayeel', 'Tathar', 'Raineach']) if (!seen.some(x => x.includes(n))) fail(`${n} has no name on the map with the Regions labels on`);
  });

  await section(114, 'places an event\'s page never names', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP), D = await p.evaluate(() => window.__ATLAS__.events.filter(e => (e.un || []).some(x => x.length === 1)).slice(0, 3).map(e => ({ ti: e.ti, not: e.un.filter(x => x.length === 1).map(x => x[0]) })));
    if (!D.length) fail('no such event to look at');
    for (const e of D) { await search(p, e.ti); await shot(p, e.ti.replace(/\W+/g, '_').slice(0, 40)); const t = await p.locator('#pbody').innerText();
      for (const n of e.not) if (new RegExp(`(^|\\W)${n}(\\W|$)`).test(t)) fail(`"${e.ti}" still lists ${n}, which its page never names`); }
  });

  await section(115, 'names in sentences link to the right place', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP); await search(p, 'Accept Barrens peace treaty');
    const l = p.locator('#pbody .plink', { hasText: /^the Barrens$/ }).first(); if (!(await l.count())) fail('"the Barrens" isn\'t a link');
    else { await l.click(); await p.waitForTimeout(800); await shot(p, 'the_barrens'); if (await p.locator('#peek h3').first().innerText() !== 'The Barrens') fail(`"the Barrens" opens ${await p.locator('#peek h3').first().innerText()}`); }
    await search(p, 'Construct The Unbound Steel Hall'); await shot(p, 'redoubt');
    const bad = await p.evaluate(() => [...document.querySelectorAll('#pbody .plink')].filter(e => e.textContent === 'Redoubt' && /['’]s $/.test((e.closest('.nowrap') || e).previousSibling?.textContent || '')).length); if (bad) fail('"Reumah\'s Redoubt" links to the territory Redoubt');
  });

  await section(116, 'the full sheet on a phone turned sideways', async ({ open, shot, fail }) => {
    const p = await open({ ...devices['iPhone 13 landscape'] });
    const want = async v => { for (let i = 0; i < 3 && await p.locator('#panel').evaluate(e => e.dataset.sheet) !== v; i++) { await p.tap('#handle'); await p.waitForTimeout(900); } };
    for (const n of ['Weirwater', 'Skarsind']) { await p.tap('#ph-search'); await p.fill('#q', n); await p.waitForTimeout(500); await p.locator('#results button').first().tap(); await p.waitForTimeout(1100);
      await want('full'); await shot(p, `full_${n}`);
      const hid = await p.evaluate(() => { const a = document.querySelector('.selline').getBoundingClientRect(), s = document.getElementById('panel').getBoundingClientRect(); return a.width ? Math.max(0, a.right - s.left) / a.width : 1; });
      if (hid > 0.15) fail(`${n}: ${Math.round(hid * 100)}% of it is behind the full sheet`);
      await want('half'); }
  });

  await section(117, 'a river with two names', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP);
    for (const [near, name, land] of [['Withy', 'River of Sighs', 'Astolat'], ['Holtford', 'Gancio', 'Miaren']]) {
      await search(p, near); const l = p.locator('#map .wname', { hasText: name }).first();
      if (!(await l.isVisible())) { await p.locator('#zout, [aria-label="Zoom out"]').first().click(); await p.waitForTimeout(600); }
      if (!(await l.isVisible())) { await shot(p, `${name}_not_shown`.replace(/ /g, '_')); continue; }  // no room for it at this zoom
      await l.click(); await p.waitForTimeout(1000); await shot(p, name.replace(/ /g, '_')); if (await h2(p) !== name) fail(`clicking "${name}" on the map opens "${await h2(p)}"`);
      const t = await p.locator('#pbody').innerText(); if (!t.includes(`River in `) || !t.includes(land)) fail(`${name}'s page doesn't call it a river in ${land}`); if (t.length < 250) fail(`${name}'s page is all but empty`); }
  });

  await section(118, 'a result on a line of its own', async ({ open, shot, fail }) => {
    for (const [dev, opt] of [['desktop', DESKTOP], ['phone', PHONE]]) {
      const p = await open(opt); await search(p, 'Harvester of Graves'); await shot(p, dev);
      const cut = await p.evaluate(() => { const t = document.querySelector('#peek .facts .fres'); return t && Math.round(t.closest('.facts').getBoundingClientRect().left - t.getBoundingClientRect().left); });
      if (cut === null) fail(`${dev}: the card has no result`); else if (cut > 0) fail(`${dev}: ${cut} px of the result's outline is cut off on the left`); }
  });

  await section(119, 'the map beside a phone\'s half-open sheet', async ({ open, shot, fail }) => {
    // how much of a box on the map shows above (or beside) the sheet, and where its middle is in that part (0 to 1)
    const clearOf = (p, sel) => p.evaluate(q => { const a = document.querySelector(q).getBoundingClientRect(), m = document.getElementById('map').getBoundingClientRect(), s = document.getElementById('panel').getBoundingClientRect();
      const side = s.left > m.left + m.width * .25, R = side ? s.left : m.right, B = side ? m.bottom : s.top;
      const w = Math.max(0, Math.min(a.right, R) - Math.max(a.left, m.left)), hh = Math.max(0, Math.min(a.bottom, B) - Math.max(a.top, m.top));
      return Math.round(100 * w * hh / (a.width * a.height)); }, sel);
    for (const [dev, name] of [['iPhone 13', 'upright'], ['iPhone 13 landscape', 'sideways']]) {
      const p = await open({ ...devices[dev] });
      for (const n of ['Dawn', 'Vallorn', 'Jotun']) { await search(p, n, n); await shot(p, `${name}_${n}`); const k = await clearOf(p, '.selline'); if (k < 90) fail(`${name}: only ${k}% of ${n}'s lands show beside the sheet`); }
      await p.tap('#zreset'); await p.waitForTimeout(900); await shot(p, `${name}_home`);
      await search(p, 'The Synod speaks'); await shot(p, `${name}_event`);
      const hid = await p.evaluate(() => { const s = document.getElementById('panel').getBoundingClientRect(), m = document.getElementById('map').getBoundingClientRect(), side = s.left > m.left + m.width * .25, e = window.__ATLAS__.events.find(x => x.ti === 'The Synod speaks');
        return [...document.querySelectorAll('#map .mark')].length ? [...document.querySelectorAll('#map text')].filter(x => x.checkVisibility() && Object.keys(e.pl).includes(x.textContent)).filter(x => { const r = x.getBoundingClientRect(); return side ? r.left > s.left : r.top > s.top; }).map(x => x.textContent) : []; });
      if (hid.length) fail(`${name}: ${hid.join(', ')} of the event ${hid.length > 1 ? 'are' : 'is'} behind the sheet`);
      // + keeps what's in the middle of the part you can see in the middle
      await search(p, 'Upwold'); const mid = () => p.evaluate(() => { const a = document.querySelector('.selline').getBoundingClientRect(); return [a.left + a.width / 2, a.top + a.height / 2]; });
      const a = await mid(); await p.tap('#zin'); await p.waitForTimeout(900); await shot(p, `${name}_plus`); const c = await mid();
      if (Math.hypot(a[0] - c[0], a[1] - c[1]) > 30) fail(`${name}: + slid Upwold ${Math.round(Math.hypot(a[0] - c[0], a[1] - c[1]))} px`);
    }
    // turned with nothing picked: what was in the middle still is
    const p = await open({ ...devices['iPhone 13'] }); await p.tap('#handle'); await p.waitForTimeout(900); await shot(p, 'home_half_open');
    const whole = await clearOf(p, '#map #world, #map .outline'); if (whole < 50) fail('the sheet hides the middle of the map');
    await p.setViewportSize({ width: 844, height: 390 }); await p.waitForTimeout(1200); await shot(p, 'turned');
    // and zoomed in, with the sheet closed, open, and opened then closed again
    const spot = q => q.evaluate(() => { const s = document.getElementById('panel').getBoundingClientRect(), m = document.getElementById('map').getBoundingClientRect(), side = s.left > m.left + m.width * .25, M = document.querySelector('#map .cell').getScreenCTM().inverse();
      const x = (m.left + (side ? s.left : m.right)) / 2, y = (m.top + (side ? m.bottom : Math.min(m.bottom, s.top))) / 2; return [M.a * x + M.e, M.d * y + M.f]; });
    for (const how of ['closed', 'open', 'opened_then_closed']) {
      const q = await open({ ...devices['iPhone 13'] }, URL0 + '#s=388YE%20Summer&v=5,560,420');
      if (how !== 'closed') { await q.tap('#handle'); await q.waitForTimeout(700); }
      if (how === 'opened_then_closed') { const hb = await q.locator('#handle').boundingBox(), x = hb.x + hb.width / 2; await q.mouse.move(x, hb.y + 10); await q.mouse.down(); await q.mouse.move(x, hb.y + 300, { steps: 5 }); await q.mouse.up(); await q.waitForTimeout(600); }
      const a = await spot(q); await q.setViewportSize({ width: 844, height: 390 }); await q.waitForTimeout(1200); await shot(q, `turned_${how}`); const c = await spot(q);
      const off = Math.round(Math.hypot(a[0] - c[0], a[1] - c[1])); if (off > 20) fail(`turned with the sheet ${how.replace(/_/g, ' ')}: the middle of the view moved ${off} map units`);
    }
  });

  await section(120, 'a search from the Nations tab', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP); await p.click('#tab-holders'); await p.locator('#pbody .row', { hasText: 'Navarr' }).first().click(); await p.waitForTimeout(900);
    await search(p, 'Woodbury'); await shot(p, 'woodbury');
    if (await p.locator('#map .cell.dim').count()) fail('the map is still faded round Navarr\'s lands');
  });

  await section(121, 'dots on a territory partly faded', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP), D = await p.evaluate(() => { const d = window.__ATLAS__, s = d.seasons.length - 1, t = Object.keys(d.sent[s] || {}).find(x => d.sent[s][x].some(a => !a.r)); return t && [t, d.territories.find(x => x.name === t).regions[0].name]; });
    if (!D) return; while (await p.locator('#next').isEnabled()) { await p.click('#next'); await p.waitForTimeout(300); }
    await p.evaluate(([t, r]) => window.__atlas.peek({ kind: 'r', name: r, t, r }), D); await p.waitForTimeout(900); await shot(p, 'one_region');
    const n = await p.evaluate(() => [...document.querySelectorAll('#map .sent')].filter(e => e.checkVisibility() && !e.classList.contains('back')).length); if (n !== 1) fail(`${n} areas keep bright dots, not just ${D[1]}`);
  });

  await section(122, 'who holds a region', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP); await search(p, 'Lower Saarnath'); await shot(p, 'lower_saarnath');
    const t = await p.locator('#pbody').innerText(); if (/Outside the Empire/.test(t) && /Held by The Empire/.test(t)) fail('Lower Saarnath is held by the Empire and "Outside the Empire"');
    for (let i = 0; i < 12; i++) await p.click('#prev'); await search(p, 'Karass').catch(() => {}); await shot(p, 'no_lands'); if (/\b0 regions/.test(await p.locator('#pbody').innerText())) fail('"0 regions in 0 territories"');
  });

  await section(123, 'an enclave inside a nation', async ({ open, shot, fail }) => {
    const p = await open(PHONE, URL0 + '#s=377YE%20Spring'); await search(p, 'Druj', 'Druj'); await shot(p, 'druj');
  });

  await section(124, "the Nations key on a touch tablet", async ({ open, shot, fail }) => {
    const p = await open({ ...devices['iPad (gen 7) landscape'] }); await shot(p, 'tablet');
    const low = await p.locator('#nkey button').evaluateAll(x => Math.min(...x.filter(e => e.checkVisibility()).map(e => e.getBoundingClientRect().height))); if (low < 24) fail(`the key's rows are ${Math.round(low)}px tall`);
    await p.locator('#nkey button', { hasText: 'Urizen' }).tap(); await p.waitForTimeout(900); await shot(p, 'urizen'); if (await h2(p) !== 'Urizen') fail('tapping Urizen in the key didn\'t open Urizen');
    for (const [dev, name] of [['iPhone 13', 'phone'], ['iPhone SE', 'small_phone'], ['iPhone 13 landscape', 'sideways'], ['iPhone SE landscape', 'small_sideways']]) {
      const q = await open({ ...devices[dev] }, URL0 + '#s=388YE%20Winter'); await q.tap('#ph-key'); await q.waitForTimeout(500); await shot(q, name);
      const r = await q.evaluate(() => { const nk = document.getElementById('nk'); nk.scrollTop = 1e5; const x = nk.lastElementChild.getBoundingClientRect(); return [nk.contains(document.elementFromPoint(x.left + 20, x.top + x.height / 2)), nk.clientHeight]; });
      await shot(q, name + '_end'); if (!r[0]) fail(`${name}: the key's last row stays behind the info sheet`); if (r[1] < 80) fail(`${name}: only ${r[1]}px of the key's list shows`);
    }
  });

  await section(125, 'land no one holds, and the lines in a card', async ({ open, shot, fail }) => {
    const clash = async (q, what) => { const n = await q.evaluate(() => { const b = [...document.querySelectorAll('#map .mark')].filter(e => e.checkVisibility()).map(e => e.querySelector('circle:not(.hit)').getBoundingClientRect());
      return b.flatMap((x, i) => b.slice(i + 1).filter(y => Math.hypot(x.left + x.width / 2 - y.left - y.width / 2, x.top + x.height / 2 - y.top - y.height / 2) < (x.width + y.width) / 2 - 1.5)).length; }); if (n) fail(`${what}: ${n} event count(s) drawn over another`); };
    const p = await open(DESKTOP); await search(p, 'Tsirku'); await p.click('#tab-holders'); await p.waitForTimeout(500);
    await p.locator('#pbody .row', { hasText: 'Uncontrolled' }).first().click(); await p.waitForTimeout(900); await p.locator('#nkey button', { hasText: 'Uncontrolled' }).click(); await p.waitForTimeout(900); await shot(p, 'uncontrolled');
    const t = await p.locator('#pbody').innerText(); if (/Other power/.test(t) || !/Held by no one/.test(t)) fail('land no one holds is called a power');
    const q = await open(DESKTOP); await search(q, 'Quzar'); await shot(q, 'town'); await clash(q, 'Lightsea'); const w = await q.locator('#pbody .holder').first().innerText(); if (!/^Lightsea: held by/.test(w)) fail(`a town's holder reads "${w}"`);
    await search(q, 'Siroc Bayou'); await q.locator('#pbody .plink', { hasText: 'Madruga' }).first().click(); await q.waitForTimeout(1200); await shot(q, 'card');
    const tight = await q.evaluate(() => [...document.querySelectorAll('#peek > .sub, #peek > .empty')].filter(e => { const x = e.previousElementSibling; return x && (x.matches('.psum, details')) && e.getBoundingClientRect().top - x.getBoundingClientRect().bottom < 8; }).map(e => e.textContent.slice(0, 40)));
    if (tight.length) fail(`hard against what's above: ${tight.join('; ')}`);
  });

  await section(126, 'tapping an event count beside another', async ({ open, shot, fail }) => {
    for (const dev of ['iPhone 13', 'iPhone SE']) {
      const p = await open({ ...devices[dev] }), pairs = await p.evaluate(() => { const at = e => { const r = e.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2, r: r.width / 2, n: e.parentNode.querySelector('text').textContent }; };
        const M = [...document.querySelectorAll('#map .mark')].filter(e => e.style.display !== 'none').map(e => at(e.querySelector('circle:not(.hit)'))), out = [];
        M.forEach(a => M.forEach(c => { const d = Math.hypot(a.x - c.x, a.y - c.y); if (a !== c && d < 32) out.push([a, c, d]); })); return out; });
      await shot(p, dev.replace(' ', '_')); if (!pairs.length) fail(`${dev}: no counts close together to test`);
      for (const [a, c, d] of pairs) {  // the side of a nearest c, well inside its circle
        const q = [a.x + (c.x - a.x) / d * a.r * 0.6, a.y + (c.y - a.y) / d * a.r * 0.6], got = await p.evaluate(([x, y]) => { const e = document.elementsFromPoint(x, y).find(e => e.closest('.mark')); return e && e.closest('.mark').querySelector('text').textContent; }, q);
        if (got !== a.n) fail(`${dev}: a tap on ${a.n}, beside ${c.n}, lands on ${got}`);
      }
      const [a, c, d] = pairs[0]; await p.touchscreen.tap(a.x + (c.x - a.x) / d * a.r * 0.6, a.y + (c.y - a.y) / d * a.r * 0.6); await p.waitForTimeout(900); await shot(p, 'tapped');
    }
  });

  await section(127, "a phone's Back closes what's open", async ({ open, shot, fail }) => {
    const start = 'about:blank#before', seen = p => p.evaluate(() => { if (!window.__atlas) return 'left'; const $ = id => document.getElementById(id), menu = document.querySelector('.top').classList;
      return [menu.contains('opts') && 'options', menu.contains('find') && 'search', !$('spick').hidden && 'seasons', $('mapwrap').classList.contains('keys-open') && 'key',
        !$('peek').hidden && 'card ' + $('peek-h').textContent, $('panel').dataset.sheet !== 'closed' && 'sheet', $('htitle').textContent].filter(Boolean).join(', '); });
    const begin = async (opts, hash = '') => { const p = await open(opts, start); await p.goto(URL0 + hash); await p.waitForFunction(() => window.__atlas); await p.waitForTimeout(1500); return p; };
    const back = async (p, want, what) => { await p.goBack({ waitUntil: 'commit', timeout: 4000 }).catch(() => {}); await p.waitForTimeout(700); const got = await seen(p).catch(() => 'left'); if (got !== want) fail(`${what}: Back showed "${got}", not "${want}"`); };
    const is = async (p, want, what) => { await p.waitForTimeout(500); const got = await seen(p); if (got !== want) fail(`${what}: "${got}", not "${want}"`); };
    const home = '388YE Autumn';
    await Promise.all([
      (async () => { const p = await begin(PHONE); for (const [id, w] of [['#ph-opts', 'options'], ['#ph-search', 'search'], ['#ph-key', 'key'], ['#now', 'seasons']]) { await p.tap(id); await is(p, `${w}, ${home}`, `tapping ${id}`); await back(p, home, w); } await shot(p, 'menus'); await back(p, 'left', 'nothing open'); })(),
      (async () => { // several open at once: the last one opened goes first
        const p = await begin(PHONE); await p.tap('#ph-key'); await p.waitForTimeout(300); await p.tap('#ph-opts'); await is(p, `options, key, ${home}`, 'the key, then the options'); await back(p, `key, ${home}`, 'the options opened after the key'); await back(p, home, 'the key');
        await p.tap('#ph-key'); await p.waitForTimeout(300); await p.tap('#handle'); await is(p, `key, sheet, ${home}`, 'the key, then the sheet'); await back(p, `key, ${home}`, 'the sheet opened after the key'); await back(p, home, 'the key');
        await p.tap('#ph-key'); await p.waitForTimeout(300); await p.tap('#now'); await is(p, `seasons, key, ${home}`, 'the key, then the season list'); await back(p, `key, ${home}`, 'the season list opened after the key'); await back(p, home, 'the key again'); await back(p, 'left', 'nothing open'); })(),
      (async () => { // the sheet put away and opened again over what was picked in it: the sheet goes first
        const p = await begin(PHONE); await sheetTo(p, 'half'); await p.tap('#tab-holders'); await p.waitForTimeout(400); await p.locator('#pbody .row', { hasText: 'Dawn' }).first().tap(); await p.waitForTimeout(500); await sheetTo(p, 'closed'); await p.waitForTimeout(400); await p.tap('#handle'); await is(p, 'sheet, Dawn', 'the sheet opened again');
        await back(p, 'Dawn', 'the sheet opened again'); await back(p, `Nations in ${home}`, 'the nation'); await back(p, 'left', 'nothing open');
        // and over a place reached from another: its "Back to" list is older than the sheet
        await p.goto(URL0); await p.waitForFunction(() => window.__atlas); await p.waitForTimeout(1500); await search(p, 'Mournwold', 'Territory'); await fold(p, 'Regions'); await p.locator('#pbody button.row', { hasText: 'Southmoor' }).first().tap(); await is(p, 'sheet, Southmoor', 'a region from its territory');
        await sheetTo(p, 'closed'); await p.waitForTimeout(400); await p.tap('#handle'); await p.waitForTimeout(500); await back(p, 'Southmoor', 'the sheet over a region'); await back(p, home, 'the region'); })(),
      (async () => { // a place from search, a card from its page, a second card from the first; then all the way back
        const p = await begin(PHONE); await search(p, 'Mournwold', 'Territory'); await p.locator('#pbody .plink', { hasText: 'Sarcombe' }).first().tap(); await is(p, 'card Sarcombe, Mournwold', 'a card');
        await p.locator('#peek .plink', { hasText: 'Southmoor' }).first().tap(); await is(p, 'card Southmoor, Mournwold', 'a second card'); await shot(p, 'two_cards');
        await back(p, 'card Sarcombe, Mournwold', 'the second card'); await back(p, 'sheet, Mournwold', 'the first card'); await shot(p, 'back_at_place'); if (!/t=Mournwold/.test(await address(p))) fail(`the address after Back: ${p.url()}`);
        await back(p, 'Mournwold', 'the sheet'); await back(p, home, 'the place'); await back(p, 'left', 'nothing left'); })(),
      (async () => { // opened, then closed on the page itself: no presses that do nothing
        const p = await begin(PHONE); await sheetTo(p, 'half'); await p.tap('#tab-holders'); await p.waitForTimeout(400); await p.locator('#pbody .row', { hasText: 'Dawn' }).first().tap(); await is(p, 'sheet, Dawn', 'a nation from the list');
        await back(p, `sheet, Nations in ${home}`, 'the nation'); await sheetTo(p, 'closed'); await p.waitForTimeout(500); await back(p, 'left', 'everything closed by hand'); })(),
      (async () => { // Open in Info from a card, from the season's page: Back returns to that page
        const p = await begin(PHONE); await sheetTo(p, 'full'); await fold(p, 'Pre-Anvil'); const l = p.locator('#pbody .plink:visible').first(); await l.scrollIntoViewIfNeeded(); await p.waitForTimeout(300); const top = await p.locator('#pbody').evaluate(e => e.scrollTop); await l.tap(); await p.waitForTimeout(700);
        await p.locator('#peek button', { hasText: 'Open in Info' }).tap(); await p.waitForTimeout(700); await back(p, `sheet, ${home}`, 'a place opened from the season'); const now = await p.locator('#pbody').evaluate(e => e.scrollTop); if (Math.abs(now - top) > 40) fail(`Back to the season's page left it at ${now}, not ${top}`); await shot(p, 'season_again'); })(),
      (async () => { // a nation from search, then a place: Back returns to the nation's own page, not the list of nations
        const p = await begin(PHONE); await search(p, 'jotun', 'Barbarian power'); await is(p, 'sheet, Jotun', 'a nation from search'); await search(p, 'Mournwold', 'Territory'); await back(p, 'sheet, Jotun', 'a place found after a nation'); if (await h2(p) !== 'Jotun' || await selected(p) !== 'Jotun') fail(`Back to a nation showed "${await h2(p)}" under ${await selected(p)}`); await shot(p, 'nation_again'); })(),
      (async () => { const p = await begin(PHONE, '#s=388YE%20Autumn&t=Bregasland'); await back(p, 'left', 'a link someone sent'); })(),
      (async () => { // a link someone sent, then another place tapped on the map: that tap is what Back undoes first
        const p = await begin(PHONE, '#s=388YE%20Autumn&t=Bregasland'); await sheetTo(p, 'closed'); await p.waitForTimeout(400); const spot = await p.locator('#map .tlabel', { hasText: 'Mournwold' }).first().boundingBox(); await p.touchscreen.tap(spot.x + spot.width / 2, spot.y + spot.height / 2); await is(p, 'Mournwold', 'another place tapped');
        await back(p, home, 'the place tapped after a sent link'); await back(p, 'left', 'nothing left after a sent link'); })(),
      (async () => { // the key over a sent link's sheet, then that sheet put away: the key still has its press
        const p = await begin(PHONE, '#s=388YE%20Autumn&t=Bregasland'); await p.tap('#ph-key'); await is(p, 'key, sheet, Bregasland', "the key over a link's sheet"); await sheetTo(p, 'closed'); await is(p, 'key, Bregasland', "the link's sheet put away");
        await back(p, 'Bregasland', 'the key over a sent link'); await back(p, 'left', 'only the link is left'); })(),
      (async () => { // Forward past something Back closed, on to a page visited after it
        const p = await begin(PHONE); await p.tap('#ph-key'); await p.waitForTimeout(500); await p.goto('about:blank#after'); await p.waitForTimeout(400); await p.goBack({ waitUntil: 'commit', timeout: 6000 }).catch(() => {}); await p.waitForFunction(() => window.__atlas); await p.waitForTimeout(1200);
        if (/key/.test(await seen(p))) await back(p, home, 'the key, back from another page'); const on = async () => { await p.goForward({ waitUntil: 'commit', timeout: 4000 }).catch(() => {}); await p.waitForTimeout(900); return p.url(); };
        let n = 0; while (!/#after/.test(await on()) && ++n < 4); if (n > 1) fail(`Forward got to the page after in ${n + 1} presses${n > 3 ? ', or never' : ''}`); })(),
      ...[DESKTOP, PHONE].map(dev => (async () => { // a second link pasted into the same tab: Back brings the first one's view again, Forward the second's
        const p = await begin(dev, '#s=388YE%20Autumn&t=Bregasland'), title = async (want, w) => { await p.waitForTimeout(900); const got = await h2(p); if (got !== want) fail(`${w}: showed "${got}", not "${want}"`); };
        await p.evaluate(() => { location.hash = '#s=388YE%20Autumn&t=Mournwold'; }); await title('Mournwold', 'a pasted link'); await p.goBack({ waitUntil: 'commit', timeout: 4000 }).catch(() => {}); await title('Bregasland', 'Back from a pasted link'); await p.goForward({ waitUntil: 'commit', timeout: 4000 }).catch(() => {}); await title('Mournwold', 'Forward to it');
        await p.goBack({ waitUntil: 'commit', timeout: 4000 }).catch(() => {}); await p.waitForTimeout(700); await back(p, 'left', 'the first link'); })()),
      (async () => { const p = await begin(PHONE); await search(p, 'Mournwold', 'Territory'); await p.waitForTimeout(500); await p.reload(); await p.waitForTimeout(2000); let n = 0; while (await seen(p).catch(() => 'left') !== 'left' && n < 5) { const was = await seen(p); await p.goBack({ waitUntil: 'commit', timeout: 4000 }).catch(() => {}); await p.waitForTimeout(700); n++; if (await seen(p).catch(() => 'left') === was) fail(`after a reload, Back did nothing at "${was}"`); } if (n > 3) fail(`after a reload it took ${n} presses to leave`); })(),
      (async () => { const p = await begin(DESKTOP); await search(p, 'Mournwold', 'Territory'); await p.locator('#pbody .plink').first().click(); await p.waitForTimeout(500); await back(p, 'left', 'on a computer, as before'); })(),
    ]);
  });

  await section(128, 'a phone turned with a card open', async ({ open, shot, fail }) => {
    const side = { ...devices['iPhone 13 landscape'] }, up = devices['iPhone 13'].viewport;
    const middle = p => p.evaluate(() => { const { st, viewArea } = window.__atlas, [x, y, w, h] = viewArea(); return [(x + w / 2 - st.x) / st.k, (y + h / 2 - st.y) / st.k, st.k]; });
    const land = p => p.evaluate(() => { const m = document.getElementById('map').getBoundingClientRect(), foot = document.getElementById('panel').getBoundingClientRect(); let n = 0, k = 0;  // how much of the open part of the map has land or named sea on it
      for (let x = m.left + 20; x < m.right - 20; x += 24) for (let y = m.top + 20; y < Math.min(m.bottom, foot.top) - 10; y += 24) { k++; const e = document.elementsFromPoint(x, y).find(e => e.closest('#map')); if (e && e.matches('.cell, .sea, .mark *')) n++; } return n / k; });
    for (const [name, ready] of [['zoomed in', async p => { await search(p, 'Mournwold', 'Territory'); }], ['the whole map', async p => { await p.tap('#ph-search'); await p.waitForTimeout(200); await p.keyboard.press('Escape'); await p.waitForTimeout(300); }]]) {
      const p = await open(side); await ready(p); if (name !== 'zoomed in') await sheetTo(p, 'half'); await p.waitForTimeout(500);
      const was = await middle(p); if (name !== 'zoomed in') await fold(p, 'Pre-Anvil'); const l = p.locator('#pbody .plink:visible').first(); await l.scrollIntoViewIfNeeded(); await l.tap(); await p.waitForTimeout(900); await shot(p, name.replace(/ /g, '_') + '_card');
      await p.setViewportSize(up); await p.waitForTimeout(1200); await shot(p, name.replace(/ /g, '_') + '_turned'); await p.tap('#peek .x'); await p.waitForTimeout(1200); await shot(p, name.replace(/ /g, '_') + '_left');
      const now = await middle(p), full = await land(p); if (full < (name === 'zoomed in' ? 0.6 : 0.5)) fail(`${name}: only ${Math.round(full * 100)}% of the map's window has any map in it`);
      if (name === 'zoomed in' && (Math.hypot(now[0] - was[0], now[1] - was[1]) > 60 || Math.abs(now[2] - was[2]) > 0.1)) fail(`${name}: the middle moved from ${was.map(x => x.toFixed(1))} to ${now.map(x => x.toFixed(1))}`);
    }
  });

  await section(129, 'where a fight was', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP, URL0 + '#s=388YE%20Autumn&t=Reikos'), named = l => l.allInnerTexts().then(x => x.join(' | '));
    const at = await named(p.locator('#pbody .fbtn')); if (!at) fail('Reikos lists no fight'); await p.locator('#pbody .fbtn', { hasText: /Druj/ }).first().click(); await p.waitForTimeout(900); await shot(p, 'reikos_fight');
    // what the card lights up on the map, against each territory's own outline
    const lit = p => p.evaluate(() => { const d = document.querySelector('.peekline').getAttribute('d') || '', n = (d.match(/-?[\d.]+/g) || []).map(Number), xs = n.filter((_, i) => i % 2 === 0), ys = n.filter((_, i) => i % 2); return n.length ? [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)].map(Math.round) : null; });
    const one = await lit(p); if (!one || one[2] - one[0] > 80) fail(`the fight at Nikal's Redoubt lights up ${one}, more than Chalcis Mount`);
    for (const [s, t, not] of [['388YE Autumn', 'Reikos', 'Redoubt'], ['381YE Autumn', 'Zenith', 'Morrow'], ['381YE Autumn', 'Spiral', 'Redoubt'], ['382YE Autumn', 'Kahraman', 'Reinos'], ['383YE Winter', 'Segura', 'Reinos'], ['385YE Summer', 'Weirwater', 'Karov'], ['388YE Autumn', 'Forest of Ulnak', '']]) {
      const q = await open(DESKTOP, `${URL0}#s=${encodeURIComponent(s)}&t=${encodeURIComponent(t)}`), has = await named(q.locator('#pbody .fbtn')); if (!has) fail(`${t}, ${s}: its fight isn't listed`);
      if (!not) { await q.locator('#pbody .fbtn').first().click(); await q.waitForTimeout(900); await shot(q, 'ulnak'); if (!await lit(q)) fail('the Forest of Ulnak skirmish lights up nothing'); }
      else { await go2(q, s, not); const wrong = (await q.locator('#pbody .fbtn').allInnerTexts()).filter(x => has.split(' | ').includes(x)); if (wrong.length) fail(`${not}, ${s} lists ${t}'s fight: ${wrong.join('; ')}`); } }
  });

  await section(130, 'names in the dark theme', async ({ open, shot, fail }) => {
    for (const [colorScheme, least] of [['dark', 4], ['light', 2]]) for (const dev of [DESKTOP, PHONE]) { const p = await open({ ...dev, colorScheme }, URL0 + '#s=388YE%20Autumn&t=Broc%C3%A9liande'); if (dev === PHONE) await sheetTo(p, 'closed');
      for (let i = 0; i < 2; i++) { await tap(p, p.locator('#zin')); await p.waitForTimeout(500); } await p.waitForTimeout(900); await shot(p, `${colorScheme}_vallorn_${dev === PHONE ? 'phone' : 'desktop'}`);
      const r = await p.evaluate(() => { const px = document.createElement('canvas').getContext('2d', { willReadFrequently: true }), L = c => { px.fillStyle = c; px.fillRect(0, 0, 1, 1); const v = [...px.getImageData(0, 0, 1, 1).data].slice(0, 3).map(x => (x /= 255) <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
        const C = (a, b) => { const x = L(a), y = L(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); }, root = getComputedStyle(document.documentElement), v = n => root.getPropertyValue(n).trim(), fill = s => getComputedStyle(document.querySelector(s)).fill;
        return { far: C(fill('.farname:not(.seaname)'), v('--far')), sea: C(fill('.farname.seaname'), v('--sea')), minor: C(fill('.rlabel.minor'), v('--surface')) / C(fill('.rlabel:not(.minor)'), v('--surface')) }; });
      if (r.far < least || r.sea < least) fail(`${colorScheme}: names beyond the Empire at ${r.far.toFixed(1)}:1 on land, ${r.sea.toFixed(1)}:1 on sea`); if (colorScheme === 'dark' && r.minor < 0.95) fail(`dark: region names on land outside the Empire are fainter than the rest`);
      if (dev === DESKTOP) { await go2(p, '388YE Autumn', 'Mountains of the Moon'); await p.click('#zout'); await p.waitForTimeout(500); await p.click('#zout'); await p.waitForTimeout(900); await shot(p, `${colorScheme}_beyond`); } }
  });

  await section(131, 'Imperial land with no nation', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP); await p.click('#tab-holders'); await p.locator('#pbody .row', { hasText: 'no nation assigned' }).first().click(); await p.waitForTimeout(700); await p.locator('#nkey button', { hasText: 'no nation assigned' }).click(); await p.waitForTimeout(900); await shot(p, 'picked');
    const t = await p.locator('#pbody .holder').first().innerText(); if (t.trim() !== 'Imperial land') fail(`it's called "${t}"`); await p.fill('#q', 'the empire'); await p.waitForTimeout(500); await shot(p, 'search'); if (/no nation assigned\)?\s*Imperial nation/.test(await p.locator('#results').innerText())) fail('search calls it an Imperial nation');
  });

  await section(132, 'sharp soon after a pinch', async ({ open, shot, fail }) => {
    const p = await open(PHONE), cdp = await p.context().newCDPSession(p), m = await p.locator('#map').boundingBox(), cx = m.x + m.width / 2, cy = m.y + m.height / 2;
    await p.waitForFunction(() => document.querySelector('.bake[data-ready]')); const touch = (type, pts) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: pts.map(([x, y], id) => ({ x, y, id })) });
    // every picture shown from the moment the fingers lift: how zoomed it is, and whether it's only what's on screen
    await p.evaluate(() => { window.__seen = []; addEventListener('touchend', () => { const { painter, st } = window.__atlas; let last = painter.front; const f = () => { const c = painter.front; if (c !== last || c.view.k !== (window.__k || 0)) { last = c; window.__k = c.view.k; window.__seen.push([c.view.k === st.k, !!c.view.quick]); } requestAnimationFrame(f); }; f(); }, { once: true, capture: true }); });
    await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
    await touch('touchStart', [[cx - 40, cy], [cx + 40, cy]]); for (let i = 1; i <= 20; i++) await touch('touchMove', [[cx - 40 - 4 * i, cy], [cx + 40 + 4 * i, cy]]); await touch('touchEnd', []);
    await p.waitForFunction(() => window.__atlas.painter.front.view.k === window.__atlas.st.k, null, { timeout: 15000 }); await shot(p, 'first_sharp');
    await cdp.send('Emulation.setCPUThrottlingRate', { rate: 1 }); await p.waitForFunction(() => document.querySelector('.bake[data-ready]'), null, { timeout: 15000 }); await p.waitForTimeout(400); await shot(p, 'finished');
    // pinched again while that first picture is the one on screen: the next must be drawn out of sight, not over it
    await p.evaluate(() => { const { painter } = window.__atlas; window.__over = 0; let c = null, v = null; const f = () => { if (painter.front === c && c.view !== v) window.__over++; c = painter.front; v = c.view; requestAnimationFrame(f); }; f(); });
    await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
    for (const [d0, d1] of [[120, 60], [60, 110], [110, 70]]) { await touch('touchStart', [[cx - d0, cy], [cx + d0, cy]]); for (let i = 1; i <= 12; i++) { const d = d0 + (d1 - d0) * i / 12; await touch('touchMove', [[cx - d, cy], [cx + d, cy]]); } await touch('touchEnd', []);
      await p.waitForFunction(() => { const { painter, st } = window.__atlas; return painter.front.view.quick && painter.front.view.k === st.k; }, null, { timeout: 15000, polling: 'raf' }).catch(() => fail('no quick picture after pinching again')); }
    await cdp.send('Emulation.setCPUThrottlingRate', { rate: 1 }); await p.waitForFunction(() => document.querySelector('.bake[data-ready]'), null, { timeout: 15000 }); await p.waitForTimeout(400); await shot(p, 'again');
    const over = await p.evaluate(() => window.__over); if (over) fail(`the picture on screen was drawn over ${over} time(s) after pinching again`);
    const seen = await p.evaluate(() => window.__seen), end = await p.evaluate(() => !!window.__atlas.painter.front.view.quick);
    if (!seen.some(([sharp, quick]) => sharp && quick)) fail(`what's on screen wasn't drawn first: ${JSON.stringify(seen)}`); if (end) fail('the map is left as the picture that stops at the edges of the screen');
  });

  await section(133, 'counts on their own land', async ({ open, shot, fail }) => {
    for (const [name, dev, most] of [['phone', PHONE, 6], ['desktop', { viewport: { width: 1280, height: 800 } }, 3]]) { const p = await open(dev); if (dev === PHONE) await sheetTo(p, 'closed'); await p.waitForTimeout(500);
      const bad = await p.evaluate(async () => { const A = window.__atlas, out = []; for (let s = 0; s < 49; s++) { A.setSeason(s); await new Promise(f => setTimeout(f, 15)); for (const x of A.labels().nations) if (x.prim && x.count === 'other') out.push(`${x.id} in season ${s}`); } return out; });
      if (bad.length > most || bad.some(x => /^(The League|Urizen|Highguard)/.test(x))) fail(`${name}: counts on someone else's land: ${bad.join(', ')}`); await p.waitForTimeout(900); await shot(p, name); }
  });

  await section(134, 'readable on a computer', async ({ open, shot, fail }) => {
    for (const viewport of [{ width: 1280, height: 720 }, { width: 1920, height: 1080 }]) { const p = await open({ viewport }); await p.waitForTimeout(600); await shot(p, viewport.width);
      const r = await p.evaluate(() => { const px = e => parseFloat(getComputedStyle(e).fontSize), t = [...document.querySelectorAll('.mark text')].filter(e => e.getBoundingClientRect().width), s = document.getElementById('map').getScreenCTM().a * window.__atlas.st.k; return { row: px(document.querySelector('.nkey button')), count: Math.min(...t.map(e => parseFloat(e.style.fontSize) * s)), key: document.querySelector('.nkey').getBoundingClientRect().width }; });
      if (r.row < 14 || r.key > 240) fail(`${viewport.width}: key rows ${r.row}px in a key ${Math.round(r.key)}px wide`); if (r.count < 7) fail(`${viewport.width}: a count's number is ${r.count.toFixed(1)}px`); }
  });

  await section(13, 'the closed sheet waits', async ({ open, shot, fail }) => {
    const text = p => p.evaluate(() => document.getElementById('pbody').textContent), size = p => p.evaluate(() => document.getElementById('pbody').querySelectorAll('*').length);
    for (const hash of ['', '#s=388YE%20Autumn&t=Reikos', '#s=385YE%20Summer&t=Holberg']) { const p = await open(PHONE, URL0 + hash); if (await p.evaluate(() => document.getElementById('panel').dataset.sheet) !== 'closed') await sheetTo(p, 'closed'); await p.reload(); await p.waitForTimeout(1500);
      if (await p.evaluate(() => document.getElementById('panel').dataset.sheet) === 'closed') { await p.tap('#next').catch(() => {}); await p.tap('#prev').catch(() => {}); await p.waitForTimeout(500); const n = await size(p); if (n > 0 && !hash) fail(`${n} things are in the closed sheet`); }
      await sheetTo(p, 'half'); await p.waitForTimeout(500); await shot(p, `opened_${hash.split('t=')[1] || 'season'}`); const got = await text(p); for (const b of ['#prev', '#next']) { await p.tap(b); await p.waitForTimeout(400); }
      if (got.length < 100 || got !== await text(p)) fail(`${hash || 'the season'}: the opened sheet says something else than one built at once`);
      // where the reader was survives closing the sheet, stepping a season there and back is a new page
      await p.evaluate(() => { document.getElementById('pbody').scrollTop = 60; }); const at = await p.evaluate(() => document.getElementById('pbody').scrollTop); await sheetTo(p, 'closed'); await sheetTo(p, 'half'); await p.waitForTimeout(300);
      if (Math.abs(at - await p.evaluate(() => document.getElementById('pbody').scrollTop)) > 2) fail(`${hash || 'the season'}: closing and opening the sheet lost the reader's place`);
      const f = await p.$('#pbody details:not([open]) > summary:visible'); if (f) { await f.tap(); await p.waitForTimeout(300); if ((await f.evaluate(e => e.parentElement.textContent.length - e.textContent.length)) < 5) fail(`${hash || 'the season'}: "${await f.textContent()}" opens empty`); await shot(p, `fold_${hash.split('t=')[1] || 'season'}`); } }
  });

  await section(14, 'late text leaves the map alone', async ({ open, shot, fail }) => {
    const p = await open(DESKTOP); let go; const gate = new Promise(f => { go = f; }); await p.route(/summaries\/(index|s\d+)\.json|(place|season|fight|town)_summaries\.json/, async r => { await gate; await r.continue(); });
    await p.goto('about:blank'); await p.goto(URL0 + '#s=388YE%20Autumn&t=Reikos'); await p.waitForTimeout(2500); const before = await p.evaluate(() => { window.__muts = 0; new MutationObserver(x => { window.__muts += x.length; }).observe(document.getElementById('map'), { subtree: true, childList: true, attributes: true, characterData: true }); const b = document.getElementById('pbody'); b.scrollTop = 40; return [b.scrollTop, b.textContent.length]; });
    await shot(p, 'before'); go(); await p.waitForTimeout(1500); await shot(p, 'after'); const after = await p.evaluate(() => [document.getElementById('pbody').scrollTop, document.getElementById('pbody').textContent.length, window.__muts]);
    if (after[1] <= before[1]) fail(`no text arrived (${before[1]} characters, then ${after[1]})`); if (after[2]) fail(`the map changed ${after[2]} times`); if (after[0] !== before[0]) fail(`the reader was moved from ${before[0]} to ${after[0]}`);
  });

  await section(135, 'Back brings the map too', async ({ open, shot, fail }) => {
    // how much of the picked place shows in the open part of the map
    const seen = p => p.evaluate(() => { const A = window.__atlas, [ax, ay, aw, ah] = A.viewArea();
      const t = A.st.sel, r = window.__ATLAS__.territories.find(x => x.name === t.t).regions.find(x => x.name === t.r), [cx, cy] = r.centre, x = cx * A.st.k + A.st.x, y = cy * A.st.k + A.st.y; return [t.r, x > ax && x < ax + aw && y > ay && y < ay + ah]; });
    for (const [name, dev] of [['phone', PHONE], ['desktop', DESKTOP]]) for (const how of ['link', 'gesture']) { if (how === 'gesture' && dev !== PHONE) continue;
      const p = await open(dev); await search(p, 'The Chase', 'Region'); await search(p, 'Woodbury', 'Region'); await shot(p, `${name}_${how}_away`);
      if (how === 'link') await tap(p, p.locator('#pbody .back')); else await p.goBack(); await p.waitForTimeout(1300); await shot(p, `${name}_${how}_back`);
      const [r, ok] = await seen(p); if (r !== 'The Chase' || !ok) fail(`${name}, ${how}: back at ${r}, ${ok ? 'in' : 'out of'} view`); }
  });

  await b.close();
  fs.writeFileSync(`${OUT}/report.json`, JSON.stringify(report, null, 1));
  const bad = Object.values(report).reduce((k, r) => k + r.problems.length, 0), shots = Object.values(report).reduce((k, r) => k + r.shots.length, 0);
  console.log(`${bad} problem(s); ${shots} screenshots in ${OUT}. Now read every one.`);
  process.exit(bad ? 1 : 0);
})();
