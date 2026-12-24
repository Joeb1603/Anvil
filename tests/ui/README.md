# Browser checks for the atlas

Playwright scripts that drive the built page (`map/index.html`) and check behaviour a glance at a screenshot
misses. Serve the map first, then run a check:

    cd map && python3 -m http.server 8767 &
    node tests/ui/card_links.js            # exits non-zero if anything fails

- `card_links.js` opens the card for every territory and Imperial nation, on a desktop and a phone screen,
  opens Events and checks the number of cards against the heading (up to the 40-event preview limit).
  It expands Read more and Key history, scrolls each distinct place link into view and checks that
  the card shows the place clicked, that a town names its region, that the place is
  outlined, sits inside the visible part of the map (not under the card or sheet), is roughly centred and big
  enough to see, and that the card's Back button returns to the card before. It reports event links separately so a loss of coverage is visible.
  The whole run is about 17,000 checks and takes most of an hour. `card_links.js 8767 1/3`, `2/3` and `3/3` split it between three
  runs that can go at the same time and together check the same things.

- `gestures.js <outdir>` pinches and drags the map on a phone with real touch events, on a CPU slowed four times
  (a mid-range phone). It fails if the map stutters while fingers are on it (one frame in ten over 70 ms, or any
  over 400 ms), if the browser repaints the page while fingers move the map (more than 4 times a gesture; 1 or 2 now,
  about 48 before the map moved as a picture), if the map doesn't zoom or move with the fingers, or if names disappear,
  reflow on a pure pan or fail to update within a second after zooming. Then, zoomed in, it drags and pinches the
  phone's own drawing of the map: it fails if that isn't what moves under the fingers, leaves an empty edge mid-gesture,
  isn't sharp again after they lift, or stutters (one frame in ten over 50 ms). Last, it makes gestures about a second
  apart and fails if any finger waits over 800 ms for the page to notice it: testing single gestures with long rests
  between them missed that for a long time, though it was the lag people felt. It also checks that moving two fingers together pans at the same zoom, a slow
  drag keeps the selected place, and Search focuses the input inside the tap handler. Saves a screenshot after
  each gesture; read them. About a minute.

- `app.js <outdir>` checks the atlas installed on a Home Screen, and the guide behind the ? button. It publishes the
  built site to a folder of its own and serves it itself, so the site can go down, slow to a crawl, be updated, or be
  caught half-updated: the app must open each time, never with files from two versions, and an ordinary visit must save
  nothing. It opens the guide on six screens, light and dark; read the screenshots. Run it after any change to
  `map/sw.js`, `mapbuilder/webapp.py`, the header or what the page downloads. About 20 seconds. It can only pretend to be
  installed (`navigator.standalone`), in Chrome: adding it on a real iPhone still needs a person.

- `canvas_match.js <outdir>` compares the phone's own drawing of the map with the live map under it, pixel by pixel, in
  seven states (home, zoomed in, a selection, a faded nation, another season, colour-blind colours), light, dark, sideways
  and as an older Safari would draw it. It fails if over 0.12% of the map differs or a hairline crosses the empty background, and saves the two and their difference
  side by side. Run it after any change to what the map draws or how it's styled. About half a minute.

- `tour.js <outdir>` is a fixed tour of every kind of screen, with real clicks, on a desktop, a phone and in dark
  mode: the season overview from the top and with each fold open, the latest season, a nation (Key history
  folded and open, its lands, its events), a territory, a region (its towns), a town card, an event and a nation
  card. Desktop shots are cropped to the panel or card so they can be read at full size. Run it after every
  change and read every screenshot in full, not only the part you changed: whether each fold holds what its
  title says and nothing else, whether a control sits with what it controls (the event-type filter with the
  events), and what now sits next to the change. It was added after two such problems reached the user: a
  nation's list of lands sat under a folded Key history as if it were its contents, and the event-type filter
  sat apart from the events it filters. Both were visible in earlier screenshots, but only as thumbnails, and
  only the new feature in each was looked at closely. Check it wrote `<outdir>/report.json`. It also opens a campaign from the season's Military action, a battle and a
  skirmish from the season's lists, and a place from the battle's card, and fails unless each opens its fight card and
  Back returns from the place to the fight. When opening a place from the nation history or an event on a
  phone, the tour checks that More clears the fade at the bottom of the card.

- `explore.js <outdir> [steps] [seed]` is a wandering session (on the phone, drags are real finger drags, started on
  a part of the map no card or panel covers, so they move the phone's drawing of it): real taps, clicks, drags, searches, season
  changes, rotations, cards, tabs and the key, in a random (seeded) order on a phone and a desktop, the way
  someone uses the atlas for a while. After every step it saves a screenshot and flags what a user would notice:
  page errors, sideways scrolling, text cut off, controls overlapping or too small to tap, the panel naming
  something other than what's selected, the selection off screen. It also checks that the panel stays still under your finger: two actions ("toggle an event type",
  "open or close a fold in the panel") scroll a control to the middle of the panel, tap it, and fail if that same
  control then moved more than 30px or left the screen ("the panel jumped"). This was added when switching an
  event type on a phone sent the panel back to the top: no test had ever tapped a chip after scrolling down, and
  nothing checked that a control which changes the panel in place leaves you where you were. It also fails if a full stop or comma starts a line on its own, away from the word or link before it: place
  links once let the line break between a link and its full stop ("…held Zenith" / ". The Senate…"). Its "open a fight" action taps a battle, skirmish or campaign in a list, callout or card and fails unless a fight card with a title and the wiki's record opens. It also fails if a place reached from another place or nation has no Back button, and it counts the
  panel's Back button and breadcrumbs as controls that must not overlap. Both were added when a place picked on
  the map after a nation showed no Back, and Back clipped the breadcrumb under it on a phone. A town picked from a region's "Towns and places" must open as a page in the panel, not a card: the card
  is only for names in running text, a quick look that leaves the page you're reading in place ("open a town from
  Towns and places" fails otherwise, and so does the tour). The tour also turns the phone sideways with a place picked and the panel open, and fails unless the place is
  in view beside the panel: the map used to treat the sideways panel as if it covered the bottom, and zoomed right
  out. It also fails if a card lists events outside an "Events" fold, or without "Read full article": cards had
  their own short lists until the user pointed out they should match everywhere else. Then look through the screenshots too: the
  flags catch the mechanical problems, your eye catches the rest. Check it wrote `<outdir>/report.json`; a run
  that died early must not pass for a clean one. Run several seeds after any change.

- `regressions.js <outdir> [port] [issues]` has one section for each bug reported on GitHub (#1, #4–#11), each met
  the way the reporter met it: a town or lake opened and its link reopened in a fresh tab, an event's link reloaded
  with the timeline on another season, a season's summaries failing to download once, every event type switched off,
  a reload on the Earlier history tab with an event open, search for a town or lake, Tab and Space on a type filter,
  the Great Sinkhole picked after an event on a phone, and the Play button's name as screen readers hear it (read
  from the accessibility tree). Give issue numbers (`1,8`) to run only those. Each section failed on the page before
  its fix. Writes `<outdir>/report.json` and a screenshot per step; about three minutes.
  Sections 101 to 111 come from a top-to-bottom check of the atlas in December 2026: search with typos, seasons and
  battles; upright tablets; downloads that fail; the season arrows at the ends; quick season steps on a slow phone;
  names staying sharp; trackpads; the tabs keeping their place; the key's armies-sent row; the sheet opening over a
  place; and the pointer's label during a drag. Sections 112 to 126 come from reading its screenshots and texts: one
  outline round a nation; names for lands without regions; places an event's page never names; "the Barrens" as a
  link, and halls that aren't places; the full sheet on a sideways phone; rivers with two names;
  a fight's result wrapping onto its own line; the part of the map beside a phone's half-open sheet (a nation from the
  search, an event's places, the home button, + and turning the phone); a search from the Nations tab; dots on a
  territory partly faded; who holds a region; small enclaves inside a nation's outline; the key's rows by touch,
  all in reach; what land no one holds is called, a picked region's event count beside its territory's, and the space
  between a card's lines; and taps on event counts that sit side by side. Sections 127 to 131 cover the phone's Back
  (menus, cards, places, the sheet, a sent link, a reload), a phone turned with a card open, which territory a fight was in,
  names in the dark theme, and Imperial land with no nation. Sections can run at the same time in separate folders.

`python3 tests/scraper_strict.py` (no browser, no network) runs the wiki update (`scraper/run.py --strict`) against a
stub wiki in a throwaway folder: a page whose new revision fails to download must fail the run and leave the
manifest snapshot and the rendered page where they were, and the next run must catch up.

How to read a screenshot. For each one, first say in a sentence what the person is looking at and what they
expect to see lit up, named and selected. Then check that the map's outlines, the card, the panel, the tab and the
title all agree with that, and only then look at the layout. Judge the whole screen (the tour saves every desktop
shot uncropped as `*_whole.png` beside the readable crop), never a crop or a thumbnail alone, and note what's odd,
not only what's broken.

Why problems got past testing, and what changed:
- The map was out of shot: desktop tour shots were cropped to the panel, so a wrong outline on the map couldn't
  be seen. Now every shot is also saved whole.
- Screens were checked for layout, not meaning: nothing compared what the map lit up with what the card showed.
  explore.js now fails on "two places lit" (a card on one place while the panel's selection of another is still
  outlined), and on a card that opens scrolled down, its title out of view.
- Journeys were short: one or two hops from a fresh page, while people chain links from card to card. The tour
  now runs journeys (a nation on the map, then card after card, Back, close; an event, a place in it, its card,
  Open in Info; zoomed in on rivers and lakes, then a river's name clicked through to its place) with the whole
  screen saved at every hop. The water journey fails if a river or lake name lands on another name, or if
  water names show at the nations zoom. In explore.js, half the steps carry on from what just
  opened. Run against the page before the fix, these found the outline problem 9 times and the scrolled card 9
  times in two sessions.
- Nothing reopened what it had opened, and nothing used the keyboard or a bad network: every check carried on
  in the tab it started in, so share links that dropped a town, a tab or the season (#1, #4, #7, #10) all looked
  right; no check pressed Space on a filter (#9), switched every filter off (#6), let a download fail (#5) or read
  the names screen readers hear (#11); and search was only ever tried with territory, region and event names (#8).
  regressions.js now copies the address bar into a fresh tab after each journey, drives filters with Tab and Space,
  fails a download once, and reads the accessibility tree.

- Only what had been reported was checked, on two window sizes: names left soft on the map after opening two places
  showed at 1366 × 800 and not at 1400 × 900, where every check ran; nobody held a tablet upright, misspelt a name,
  used a trackpad, or opened the sheet over a nation picked from the key. And a picture of one name alone makes the
  browser draw it afresh, and sharp: measure how things look on a picture of the whole page. Sections 101 to 111 of
  regressions.js do these.
- Every layout check passed while about 90 lines said a territory "held by Grendel" that the Brass Coast mostly held:
  the summariser had been told so. Read what a text is told, not only the text, and check a claim the map can answer
  (who held it that season) against the map: `tests/summary_checks.py` now does. A list of 600 false alarms hides the
  real ones too: its name check now lists about 150.

How to test a change (what these were built from): drive the page the way a person does (real clicks and taps,
not the `__atlas` helpers); test the moments around the change, not just the change (a card or event open, a
phone turned sideways, a panel open); look at every screen after every action, not only the ones you expect to
change; and ask "would someone using this be happy right now", not only "did my change work".

**Fight accounts.** After any change to the fight prompt or sources, and after a summary run, run
`python3 tests/fight_accounts.py` (no browser needed): layout tests can't see an account that reads wrongly, such as
an offered battle told as if fought. Also read a few cards of each result against their wiki record.

**What the summaries say.** Every AI-written text can look perfect and still be wrong. After a change to what a
summariser is given or told, and after a summary run, run `python3 tests/summary_checks.py` (no browser needed; it
writes `map/summary_checks.md`): names its sources never use, recap headlines claiming a whole territory, passed
motions with no change of control, territories given to the wrong holder, pinned corrections lost. Then read a few new texts of each kind against the wiki
page they came from, and log what you checked (`python3 -m mapbuilder.review`, `map/review/log.json`).

**Water.** After any change to rivers or lakes run `python3 tests/water_places.py` (no browser needed): every lake,
pool or spring the wiki names as a place must have a lake drawn in its region, unless it is listed as one the
wiki's maps don't draw. It caught nothing the eye hadn't, so also sweep the illustrated map tile by tile: some water
is drawn in black ink (the Keyursal crater) or has its shore hidden under a name (Luhguren).

**Coastlines.** After any change to the coasts (`mapbuilder/coast.py`, `map/world.json` or the outlines) run
`python3 tests/coast.py` (no browser needed: rasterises what the page draws and fails on any sliver of sea or land,
any spike, Fjorknae cut off from the land it joins, or a territory whose border with the lands beyond has grown),
and `python3 tests/coast.py --compare IMAGE OUT.png` to see our outlines over the community map (scratch only), then `node tests/ui/coast_zoom.js OUT POINTS.json` with points
all round our coast and the square's edges, and read every close-up, light and dark. Slivers only show zoomed in:
the whole-map shots in the tour never catch them.

`tests/colours.py` (no browser needed) checks the nation colours in all four sets (normal and colour-blind mode,
light and dark) stay distinct for neighbours and, in colour-blind mode, for any two nations, under simulated
colour blindness. It also fails if a colour sits outside any rule (the browser then drops the whole rule, silently) or
if the dark colours for a dark device differ from those for the Theme button's Dark. Run it after any colour change.

The page exposes `window.__atlas` for these scripts: `view(k, cx, cy)`, `setSeason(i)`, `select(t, r)`,
`pickNation(id, from)`, `peek(target)`, `closePeek()`, `labels()` (a report of the last name placement) and `back()`
(how many things are open, and how many presses of the phone's Back they would take: explore.js fails if they differ).
- A picked region's event count was drawn on top of its territory's, reading "1 6", and on a phone a tap on one count
  could open the nation whose count sat beside it. Screenshots showed the first at one place in a dozen, and every
  tap test aimed at the middle of a count on its own. explore.js now fails when two counts overlap, and section 126
  taps the near side of counts that sit together.
- Every script closed things with the page's own buttons and none pressed the phone's Back, so nobody saw that it left the
  page. explore.js now presses it often, and fails if it closes anything but the last thing opened. Turns were only tried
  with a card open, never followed by closing the card; section 128 does both. Fights were checked for having an outline, not
  for which territory it was round: section 129 checks six whose place text names a second territory.
- Some loads never reach the test tool's "network idle", though the page has fetched everything within three seconds. The
  scripts wait for it for six seconds at most, then carry on: a section that "stopped" there said nothing about the page.
- Counts on a neighbour's land were read off screenshots of the latest season only. Section 133 now steps through every
  season on a phone and a computer and asks the page where each count went (`labels()` in `window.__atlas`). A count can
  be on its own land and still look like someone else's, beside another nation's name: look for that in the screenshots.
- Sizes were only looked at in screenshots, where small text is easy to excuse: section 134 measures the key's rows and
  the counts' digits on a laptop and a big screen. Section 132 checks that what's on screen sharpens first after a pinch,
  135 that Back to a place brings the map to it (explore.js had said so as "off the map view": read its problems even when
  every page looks right),
  13 that a phone's closed sheet is empty and opens the same, 14 that late text never touches the map.
