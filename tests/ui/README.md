# Browser checks for the atlas

Playwright scripts that drive the built page (`map/index.html`) and check behaviour a glance at a screenshot
misses. Serve the map first, then run a check:

    cd map && python3 -m http.server 8767 &
    node tests/ui/card_links.js            # exits non-zero if anything fails

- `card_links.js` opens the card for every territory and Imperial nation, on a desktop and a phone screen,
  follows every place link in it (a town's link opens its region, and the card must say where the town is), and checks that the card shows the place clicked, that the place is
  outlined, sits inside the visible part of the map (not under the card or sheet), is roughly centred and big
  enough to see, and that the card's Back button returns to the card before. About 2,800 checks, a few minutes.

- `tour.js <outdir>` is a fixed tour of every kind of screen, with real clicks, on a desktop, a phone and in dark
  mode: the season overview from the top and with each fold open, the latest season, a nation (Key history
  folded and open, its lands, its events), a territory, a region (its towns), a town card, an event and a nation
  card. Desktop shots are cropped to the panel or card so they can be read at full size. Run it after every
  change and read every screenshot in full, not only the part you changed: whether each fold holds what its
  title says and nothing else, whether a control sits with what it controls (the event-type filter with the
  events), and what now sits next to the change. It was added after two such problems reached the user: a
  nation's list of lands sat under a folded Key history as if it were its contents, and the event-type filter
  sat apart from the events it filters. Both were visible in earlier screenshots, but only as thumbnails, and
  only the new feature in each was looked at closely. Check it wrote `<outdir>/report.json`.

- `explore.js <outdir> [steps] [seed]` is a wandering session: real taps, clicks, drags, searches, season
  changes, rotations, cards, tabs and the key, in a random (seeded) order on a phone and a desktop, the way
  someone uses the atlas for a while. After every step it saves a screenshot and flags what a user would notice:
  page errors, sideways scrolling, text cut off, controls overlapping or too small to tap, the panel naming
  something other than what's selected, the selection off screen. It also checks that the panel stays still under your finger: two actions ("toggle an event type",
  "open or close a fold in the panel") scroll a control to the middle of the panel, tap it, and fail if that same
  control then moved more than 30px or left the screen ("the panel jumped"). This was added when switching an
  event type on a phone sent the panel back to the top: no test had ever tapped a chip after scrolling down, and
  nothing checked that a control which changes the panel in place leaves you where you were. It also fails if a full stop or comma starts a line on its own, away from the word or link before it: place
  links once let the line break between a link and its full stop ("…held Zenith" / ". The Senate…"). It also fails if a place reached from another place or nation has no Back button, and it counts the
  panel's Back button and breadcrumbs as controls that must not overlap. Both were added when a place picked on
  the map after a nation showed no Back, and Back clipped the breadcrumb under it on a phone. A town picked from a region's "Towns and places" must open as a page in the panel, not a card: the card
  is only for names in running text, a quick look that leaves the page you're reading in place ("open a town from
  Towns and places" fails otherwise, and so does the tour). The tour also turns the phone sideways with a place picked and the panel open, and fails unless the place is
  in view beside the panel: the map used to treat the sideways panel as if it covered the bottom, and zoomed right
  out. Then look through the screenshots too: the
  flags catch the mechanical problems, your eye catches the rest. Check it wrote `<outdir>/report.json`; a run
  that died early must not pass for a clean one. Run several seeds after any change.

How to test a change (what these were built from): drive the page the way a person does (real clicks and taps,
not the `__atlas` helpers); test the moments around the change, not just the change (a card or event open, a
phone turned sideways, a panel open); look at every screen after every action, not only the ones you expect to
change; and ask "would someone using this be happy right now", not only "did my change work".

`tests/colours.py` (no browser needed) checks the nation colours in all four sets (normal and colour-blind mode,
light and dark) stay distinct for neighbours and, in colour-blind mode, for any two nations, under simulated
colour blindness. Run it after any colour change.

The page exposes `window.__atlas` for these scripts: `view(k, cx, cy)`, `setSeason(i)`, `select(t, r)`,
`pickNation(id, from)`, `peek(target)`, `closePeek()` and `labels()` (a report of the last name placement).
