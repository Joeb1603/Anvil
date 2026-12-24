# Empire Atlas

An interactive map of the Empire and its neighbours with a timeline from 376YE Winter to
388YE Winter. Open `index.html` in a browser; it is self-contained.

- **Shapes:** built top-down in `mapbuilder/coverage.py`, so every edge exists once and neighbours share
  it exactly: the land's outline comes from the wiki's territory map; it is split into territories
  (thin gaps between the wiki's outlines are divided down their middle); each territory is split
  into its regions with straight lines halfway between the regions' anchor points. The tiling is snapped
  as a whole, merged outlines heal any hairline slit, and every build checks each nation's and
  territory's outline for slits (`seam` in checks.md) so a stray line inside a nation fails the build.
- **Guide:** the ? button in the header (or the ? key) says what the atlas is, how to use it on this kind of screen, what
  the map's marks mean, and how to install it on the device it's read on, with other devices under a fold. Back, Esc, ✕
  or a tap outside closes it.
- **On a Home Screen:** the site can be installed as an app (`manifest.webmanifest`, `icons/`): its own icon, full
  screen, the phone's top bar in the page's colour. Installed, and only then, it saves the whole atlas (about 12 MB, 3.5 MB
  to download) and opens without signal; an ordinary visit saves nothing.
  - `sw.js` keeps one complete version. A new one is downloaded beside it, only the files that changed, each checked
    against its fingerprint, and takes over once it is whole. The old one stays until the page open from it reloads.
  - Opening the app asks the site for its version first: the newest page opens when it arrives within 5 seconds,
    otherwise the saved one, and a notice offers **Update** once the new version is saved. It never reloads by itself.
  - The "Publish atlas" workflow runs `python3 -m mapbuilder.webapp map _site`, which writes the version into the page
    and the list of files with their fingerprints (`offline.json`). A new file the page downloads must be added to
    `FILES` there (`tests/ui/app.js` checks). `python3 -m mapbuilder.webapp --icons` redraws the icons, from our own
    shapes and the nations' colours. The private artifact has the guide but can't be installed.
- **Selecting:** clicking the selected nation, territory, region or the sinkhole again clears it; in
  Regions view only the clicked region is outlined. Seas show their name on hover.
- **Zoom:** the mouse wheel, pinch, or the + and − buttons, which step exactly one wheel notch.
- **Map:** 62 territories and seas, 312 regions. Pan, zoom, click a territory or region. Click
  empty sea or background to clear the selection.
- **Timeline:** 49 seasons. Step through them or press Play to watch control change.
- **Colours:** each region shows who holds it that season. Imperial nations are solid colours, each its own,
  taken from the wiki's costume guides (the look-and-feel pages):
  - Dawn a bright floral pink ("bright, floral, heraldic colours"), kept well apart from Varushka's red;
  - Highguard white stone ("stark black and white"; black can't be a map colour);
  - the League deep lagoon teal (the guide names no colour; purple went to the Grendel, whose colour it is);
  - the Brass Coast flame orange ("the colours of flames");
  - the Marches ochre-brown ("earthy, natural dyes, rich autumnal colours");
  - Navarr forest green ("primarily greens and browns");
  - Varushka crimson ("brilliant red");
  - Wintermark smoky ice blue ("greys, duns, smoke", pale "to blend with the icy landscape");
  - Urizen pastel lilac ("light or pastel colours");
  - the Imperial Orcs dark earth brown ("dull or dark natural shades, particularly brown").

  Nations that border each other stay clearly apart, for colour-blind eyes too (checked by `tests/colours.py`).
  Imperial land not yet given to a nation is gold. Barbarians and foreign powers are hatched with diagonal lines,
  also in the colours of the wiki's costume guides:
  - the Jotun blood red ("Red is the traditional tribal colour… dark or blood red");
  - the Grendel purple ("bright colours, especially purple");
  - the Druj dark poison green ("Green is the tribal colour", with acid greens);
  - Thule a cold winter blue (no colour in the guides; cold warlocks of Winter magic);
  - the vallorn a sickly chartreuse (the wiki's "sick, infectious wave of life" and green miasma).

  Minor foreign powers are grey and hatched. Uncontrolled land is plain stone grey. Every power is checked
  against every power it borders, Imperial or not (`tests/colours.py`).
- **Colour-blind mode** (in the map options), remembered in this browser:
  - The nation colours switch to a set tuned so that *any* two Imperial nations stay apart for colour-blind eyes,
    not just neighbours. The worst pair under simulated deuteranopia, protanopia or tritanopia goes from 2.9 to
    8.4 apart (OKLab ×100; 7.4 on the dark page). Each keeps its character where it can;
    the colours stay close to the normal ones, so each keeps its character.
  - Every Imperial nation except Dawn also gets a texture of its own (lines, dots, rings, crosses, chequers,
    zigzags…), on the map and in the keys, so no two can be confused whatever colours you see. Barbarians keep
    their diagonal stripes. The textures are softer on the dark page.
- **Keys:** the line key and, under it, a Nations key: a short scrollable list of every power's colour
  that season (click one to open it). The keys are slightly see-through and the map draws under them as usual. The
  Nations key folds away, and is folded on phones.
- **Resizing the Nations key** (desktop): drag the bar at its foot to make the list taller or shorter (or use the
  arrow keys on it); the size is remembered in this browser, and a double-click puts it back.
- **Nation names** are on by default; untick the box to rely on the key alone.
- **Labels (Auto by default):** Auto shows nation names for the first three wheel notches (every Imperial nation is
  always named), territory names in between
  and region names from the seventh wheel notch. Nations, Territories, Regions or None fix it. Nations shows only nation names at every zoom (plus the name of any territory no one holds, like Tsirku, which would otherwise be a blank block: up to 16px, in the middle of the part on screen when it fits there)
  (no sea names either, and a Nations-tab journey doesn't switch it to territories; that only happens on Auto). None hides every
  boundary line; clicks and hovers then follow the zoom, as in Auto. Territories shows territory names at every zoom.
  Labels never sit under an event-count circle.
- **Where names go:** nation, territory and region names all work the same way.
  - Each name sits where it can be largest inside its land, measured in the page's own font, on one line or,
    for long names, on two (IRON / CONFEDERACY). It shrinks to fit.
  - **Nations:** names are worked out from each season's nation borders. Up to 18px, down to 7px.
    - Every Imperial nation is named whenever it has enough land to carry a name, if need be in small type. If even
      that doesn't fit, it goes over its land where it overlaps least.
    - Other powers are named only if the name fits, or nearly fits, over their own land.
    - A power's other blocks of land are named too when the name fits inside them and isn't right beside another
      of its names: small type for Imperial nations, 9px or more for other powers.
    - Names are placed most-constrained first (the nations with the least room), so big nations move aside for
      small ones, and every name is placed before any count.
  - **Territories:** up to 12px, down to 8px.
  - **Regions:** 11px, growing to 14px with the zoom, down to 8px.
  - A territory or region name never leaves its land, except an Imperial one that almost fits, which is drawn
    at 8px.
  - Imperial nations, territories and regions are named first. Other regions' names are a touch smaller and
    lighter, and only use the room left over. Names never touch: there is always a little gap.
  - Event counts sit beside their name: below it, or else to its right, above it or to its left, wherever there
    is room with nearly all of the circle over the name's own land; if there is none, a slightly smaller circle there,
    then anywhere near on that land, then on another block of the same nation's land, and only then on someone else's
    (five times in all 49 seasons on a phone's whole map). They are larger on a computer than on a phone. A picked region's own count goes in its middle, or beside
    whatever is already there (its territory's name or count). No count is ever drawn over another: one with no room
    at this zoom waits until there is. To a finger each count is a target up to 32px across, stopping halfway to the
    next count.
  - Names are placed for the whole map, so they never move while you pan: a name scrolls off the edge with its
    land. Only zooming, the season, a selection or the label mode changes where names go.
- **Event counts** stay on for every place whatever is selected; only during a Nations-tab journey, when the
  rest of the map is faded, do they show just for the chosen nation's lands.
- **Clicking and hovering:** follow the label mode in force. In Nations mode a hover describes the
  nation, a click opens it in the Info tab, and each nation shows one event count beside its name; Territories and Regions modes count per
  territory and per region, beside the name;
  in Territories mode the territory; in Regions mode the region. Click empty map to clear.
- **Nations tab:** picking a nation outlines its lands, fades everything else and switches the map
  to territories; opening one of its territories switches to regions; the fading follows down to
  the region you open. Clicking the map (including a faded area, which selects nothing), empty space or another tab ends that and returns to the
  chosen label mode.
- **Boundary lines** follow the label mode: dark lines around each nation's land in Nations view,
  around territories in Territories view, around regions in Regions view (elsewhere region borders
  show as faint lines), in the same dark colour in light and dark mode; colours show each region's real holder, and a split
  territory reads "Mostly held by X (5 of 7 regions)".
- **Borders:** the black boundary lines (see above) mark every border. (Coloured Imperial and barbarian
  border lines were tried and retired: the black lines read better.)
- **Fighting:** crosshatched regions are ones a Wind of War names that season, where the region
  changes hands that season or the next, or its territory is split between the Empire and its
  enemies. It's an approximation of "actively contested"; the panel names the reports.
- **Rivers and lakes:** 63 rivers and streams and 32 lakes, traced from the wiki's illustrated map (the images themselves are
  never stored or shown, only the lines): every blue line on it, down to small streams, waterfalls and hot springs,
  and the Keyursal crater lake, drawn in black ink. Where a lake's shore is hidden under a name or a tree
  (Luhguren, the Wittal pond) the gap is closed by hand. The water of lands the master map leaves blank (Skallahn's
  streams into Lansipari, Mareave's Ohwinn and Blood River, a Sydathian Fens pool, the Broken Crater in Ulnak) is
  placed from the wiki's maps of those territories, lined up by their region names
  (`map/water_control_regional.json`). `tests/water_places.py` checks every lake, pool or spring the wiki names as
  a place has a lake drawn in its region (or is listed, with the reason, as one the maps don't draw). Ayereed's rivers and two in Skallahn are left out: they reach
  inlets our coast doesn't have. `python3 -m mapbuilder.water IMAGE` (IMAGE is the wiki's
  `Map-illustrated-superdetailed-full.png`) picks out the map's blue river lines and hatched lakes (or, for small lakes drawn only as an outline, the
  inside of the outline), lines them up
  with our outlines by 186 region labels (`map/water_control.json`, a smoothed spline; median error about 3
  miles), and writes `map/water.json`. Each river is one continuous line from its source to the sea, a lake or
  the river it joins (or, for a stream that ends on the map at a waterfall's foot or in a marsh, to where it
  ends): a mouth runs on to the coast (or bends onto its own shore where our coast differs from
  the picture), a tributary curves into its parent, and the line is steered clear of seas and lakes it doesn't
  belong in. Rivers are drawn as a single tapering ribbon, thin at the source and wider at the mouth, with a
  pale edge; lakes are filled shapes. Both keep the same width on screen at any zoom, sit under the borders and
  names, ignore clicks and fade with the land when a card dims the map. River and lake names appear only from
  the territory zoom (and never in Nations or None labels), are placed only where they hit no other name, and
  follow the river; a named river (the River of Sighs, the Gancio, the Couros...) or lake that has a wiki page
  opens that place when clicked, and the map pans (without zooming in) to show its region if that is off screen. Every build checks the water (`water.problems` in `mapbuilder/water.py`): no gap
  over 6 miles along a river, every river ending exactly on the sea, lake or river it flows into, no river
  crossing the sea or another lake, no bend sharper than 55° (unless that river is marked as meandering), no
  river doubling back on itself in a tiny hook (over 100° within 1.5 miles), no river crossing itself, no two mouths within 12 miles, and lakes not overlapping each other or the sea.
- **Seas and the lands beyond the Empire:** around our outlines the map shows the seas and the lands beyond the
  Empire, with the outer lands' names (Bittereast, the Vore, Kabanja, Visokuma, Thronaskoni, Xira, Jadefall,
  Claudeehl, Menendram, Tujahan, Tebukan, Ankashun, Chaubrette, the Eastern Sea, the Sea of Sighs...). Their coastlines are
  traced from a community-made map, used with its maker's permission (only the coastlines; the map itself is
  not stored or shown): `python3 -m mapbuilder.coast IMAGE` separates its cyan sea from its white land, lines it
  up with our outlines by where it writes 34 territory names (`map/coast_labels.json`; median error about 12
  miles), and writes `map/world.json`, clipped to the community map's square. Names of outer lands are upright, each placed on its own land or sea and never on ours (one with no room, like the Eastern Sea, is left out). Where its coasts run further out than our Tactical outlines, the strip in between is just our own land drawn in more detail, so it becomes sea: the sea meets our borders, and only real landmasses are drawn as lands beyond. Where it joins an outer land to ours across a narrow gap (Fjorknae to the land north of it), the join is kept. Coasts are simplified to straight runs of a few miles, like the Tactical outlines, and then our own outlines are cut out of the lands and the Sea of Snow exactly, so every shared border is one line and no hairline of sea or land can open between them; sea narrower than about 4 miles beside land becomes land, land that thin becomes sea, needle-thin corners are removed, and the lands run out to the square's edge. Inside the square anything that isn't land is drawn as sea, and a sea territory's edge against open sea has no line. Where the trace gets a stretch wrong, a correction in `map/coast_labels.json` ("sea") marks it as not land beyond: west of Hordalant, its own land runs to the sea and the lands beyond start at its straight south border. `tests/coast.py` checks for slivers, spikes, Fjorknae being joined to the land beyond, and how long each territory's border with the lands beyond is (a border that grows means outer land drawn over ours); `python3 tests/coast.py --compare IMAGE OUT.png` draws our outlines over the community map to check by eye (a scratch file, never committed or shown); `tests/ui/coast_zoom.js` takes zoomed-in close-ups all round the coasts, light and dark. The lands beyond are drawn as land: a tan fill with a faint speckle (`#wgrain`), a firm coastline and two ripple lines off each coast, like an old map. Rough borders between the named lands are guessed by `mapbuilder/coast.py` (halfway between each pair of names, `borders` in `map/world.json`) and drawn dashed, fading out away from the Empire. The map fades into its background in the shape of what is known rather than as a square: `mapbuilder/coast.py` writes a small greyscale picture (`fade` in `map/world.json`), following an edge drawn by hand round the known world (`map/fade_line.json`, traced from a sketch on the atlas): solid inside it and softening over its last ~17 miles to nothing at the line (without that file, it falls back to fading out by distance from the places we know), which masks the outer map, the land, the borders and nation names (not territory names, counts or the selection). The north-west fades far sooner, since it is mostly guesswork: the Sea of Snow's far shores fade out; Fjorknae shows only the side the captains saw from the Blood Straits and the Sea of Snow, so whether it is an island ("what looks to be a huge island", the wiki says) can't be told; Tsirku's north fades and nothing at all is drawn north of it; and Tsirku's border with Urdur is kept short. `tests/coast.py` checks each of these. The fade has no hard frame (in dark mode that background is a soft charcoal, #34333a, so the land doesn't glare against black); `tests/colours.py` therefore no longer checks the sea or land against that background, only against each other and what they touch. Seas carry a scatter of small ~ waves (an SVG pattern, `#waves`), drawn only on the seas themselves so they never show through faded land. Names follow the wiki's spellings (Kabanja, Thronaskoni, Tujahan), and where the wiki says who holds a land its name has a small line beneath: Faraden (Menendram, Tujahan, Tebukan), Axos (Kabanja, Thronaskoni, Visokuma), Jotun of Narkyst (Ankashun). Fjorknae is an island, as the wiki's Sea of Snow page describes it (across the Blood Straits from Bryadvik), with sea all round it; `tests/coast.py` checks no land beyond touches it. A sea name with no room across may run up the page (the Eastern Sea). The Sea of Snow runs right up to Tsirku (our outline of Tsirku is an estimate, and the wiki believes they border; `tests/coast.py` checks they meet). The Sea of Snow is reshaped from this map too (`seaterr` in `map/world.json`, read by the build): its sea within reach of the wiki's wedge, so land closes it on the north and west and it opens to the south. Before that, `python3 -m mapbuilder.world` traces the wiki's Tactical
  Master Map seas, which stay in `world.json` as a fallback. Lands beyond are tan in light mode and
  taupe in dark mode; anything not charted is the plain background. Uncontrolled places on our map, like
  Tsirku, keep their ordinary colour. The key lists Sea, Lands beyond the Empire and Beyond the map, and
  `tests/colours.py` checks them against each other and against what they touch.
- **Theme:** Auto (follows the device), Light or Dark, in the options row (under ☰ on phones), remembered on this
  device. The colours have their own light and dark sets, so this is how to compare them. Names on the lands and seas
  beyond the Empire, and region names outside it (the vallorn's, for one), have inks of their own in the dark
  (`--farink`, `--seaink`, `--minorink`): at least 4:1 against what they sit on.
- **Panel:** the Info tab shows the season (its changes of control and its events, each in a
  fold-out box, plus the territory table), or the selected place or nation: who holds it (a nation's panel has
  its own "Lands in <season>" section after its summary) and what happened there in the chosen season, with
  everything earlier in a fold-out Earlier history box, each linked to its wiki page. A place's or nation's events for the season
  are in an "Events (N)" box like the season overview's, with its own "Show event types" filter (shown only when the events are of more than one type; "Other" comes
  last), and a count that says "N of M" while some types are hidden (Earlier history's own count never changes with
  the filter). With every type switched off, the box (and the season overview) keeps the season's count and says
  "No events match these filters", with a Reset filters button that shows every type again; "No events recorded"
  is only for a season or place with none. Switching a type from the keyboard (Space or Enter) keeps focus on it. Earlier
  history holds two folds, "Changes of control" and "Events", the second with a filter of its own. A nation's
  "In <season>" comes before its "Lands in <season>". Filters and folds belong to their page: a page reached anew
  starts with every type shown and its folds closed, and Back returns to a page as you left it, scrolled to where
  you were. If the map had moved off the
  place, Back brings it into view again. The season's changes of control are a fold too ("Gains and losses" on a nation's page). The map's event
  counts follow the season overview's filter; cards show every type. While a card shows another place, the
  selected place's outline and heavy border are dropped, so only the card's place is lit. A place reached from another place or
  nation (on the map, in the panel or from the Nations tab) gets a Back button that retraces the way. The Nations tab lists every
  power; picking one outlines its lands and opens its holdings in place, without moving the
  list. A third tab lists earlier history.
- **The Great Sinkhole** (Lorenzo's Deep Pockets), which the wiki's map draws inside Miaren, shows as a
  black pit from 381YE Summer, when it opened (Wind of Fortune "Rocks and gravel"); before that the
  spot is ordinary land shared between Wood Heath, Vardstein Vale and Goldglades, whose borders meet in
  the middle. Hover or click it for what it is: clicking opens its page in the Info tab (on a phone, named in the
  sheet's title), in place of any event that was open.
- **Event summaries:** every event box shows a one-or-two sentence overview, a "Read more" with a
  short fuller description, and "Read full article" linking to the wiki page. With a nation,
  territory or region selected, the box says what the event means for that nation, territory or
  region; events that only mention it in passing are listed after the rest, under "Also mentioned".
  The summaries are written by Claude from each page (`mapbuilder/summarise.py`, run by the
  "Summarise events" workflow and the daily update using the `ANTHROPIC_API_KEY` repository secret),
  stored in `summaries.json` beside the page, and only rewritten when a page or its places change.
  The page doesn't download that whole file (7 MB): each build splits it into `summaries/index.json`
  (every overview, and which lines each event has: about 260 KB gzipped) and one file per season with
  the fuller text and the lines (about 40 KB gzipped each), fetched the first time something from that
  season is shown. Until it arrives a box shows the overview. If the download fails, the overview stays and the
  season is asked for again the next time it's shown (waiting a little longer after each failure, up to a minute),
  never in a loop.
  Spending is recorded in `summaries_cost.json` and capped at $95 per allowance (the full history cost
  $67.25: a 20-event pilot plus one batch of 1,951). The first allowance ran out at $80.85; a fresh $95 started in
  December 2026 (`allowance_from` in that file; `summarise.used()` counts from it).
- **Fading:** a place or nation picked from a list fades everything else, drawn over a dark layer so faded land
  goes darker in light mode as well as dark; the seas (the Bay of Catazar, the Sea of Snow) and the lands beyond
  darken with it. A town's card lights only its own region.
- **Keys:** ← and → step the timeline (as do [ and ]); once you've clicked the map, the arrows pan it instead.
- **Smooth panning:** while fingers (or the mouse) move the map, the browser slides and stretches the map it has
  already drawn, as a picture on its own layer (only while it moves: a layer kept for good left the names soft after
  opening one place and then another), and draws it properly only when they lift. Nothing is redrawn
  mid-gesture: on a slow phone, redrawing thousands of shapes, patterns and shadows every frame was what made
  dragging stutter. Land just off screen is drawn too, so a drag shows it rather than an empty edge. Mid-pinch,
  names and lines stretch with the picture until the fingers lift. Finger movements share one update per frame.
  Panning reuses the existing labels and borders.
  - **Phones show the page's own drawing of the map.** On a touch screen the browser's drawing of the live map was too
    slow to have on screen at all: it was drawn again after every gesture, and a finger landing meanwhile waited for it
    (up to two seconds on a slow phone). So there the page draws the map itself onto a canvas (`painter` in
    `template.html`), sharp, for the view and up to a third of a screen past each edge, and, once zoomed in, a softer
    canvas of the whole map under it for long drags and pinching out. Those canvases are all you ever see. Gestures and
    camera moves only slide and stretch them, which phones' graphics chips do without drawing anything.
    - The live map stays under them, see-through (which browsers skip drawing), and still takes the taps, holds the
      names and is what screen readers get.
    - When the map changes (season, selection, theme, a new zoom) or has been dragged far, the shapes and their
      styles are read off the live map and drawn again, in slices of about 8 ms that stop at once for a finger. The old
      drawing stays, and moves, until the new one is swapped in. Stepping quickly through seasons, a drawing already
      under way is finished and shown before the next begins, so the map keeps up instead of waiting for you to stop.
    - After a zoom the old picture is stretched until the new one is ready, so what's on screen is drawn first, by
      itself (`painter.quick`), and shown; then the picture that reaches past the edges, then the soft one.
    - The canvas draws everything the live map uses, in a few hundred lines. **Anything new put on the map (a new kind
      of shape, pattern, mask or filter) must be drawn there too**: `node tests/ui/canvas_match.js <dir>` compares
      the two and fails if anything is missing. Line shadows are drawn as wider, fainter lines, as blurring is very slow.
    - If the drawing ever fails, the page goes back to showing the live map, redrawn as it moves.
  After zooming, names, counts and line widths are laid out again a tenth of a second after motion stops (sooner on a phone once the fingers lift), and never while fingers are still on it (on a slow phone a single
  frame can outlast the tenth of a second). A pinch follows the midpoint of your fingers as well as their distance.
  Small movements add up to a drag, and releasing a drag or pinch leaves the selected place alone.
  Where the map sits on screen is measured once per gesture, and river ribbons are rebuilt only when the zoom
  has changed their width by a tenth. `tests/ui/gestures.js` checks it, including that the map is drawn only a few
  times per gesture.
- **Event loading:** event lists and their season summaries load when their fold opens. Incoming summaries
  update the open info panel in one batch and wait until you lift your fingers off the map.
  Open Events before using the browser’s Find on Page to search its text. Until the first opening,
  the event list is absent from the page.
- **Order:** Events come before Changes of control everywhere (the season overview, place and nation pages, and
  Earlier history). A card with fighting says where and from which reports, as the panel does.
- **Big screens:** Pre-Anvil and At Anvil start open (closed on a phone); a place's or nation's Events box starts
  closed everywhere. Either way they stay as you leave them on that page.
- **Place pages** are laid out like a nation's: the summary with its wiki link; In <season> (this season's fighting
  and armies sent at the top, then changes of control and events); the place's lands (towns, regions, exploration)
  where a nation lists its lands; then Earlier history.
- **Phones:** long lists fold, closed until tapped (the season's Territories table, a territory's Regions, a
  nation's Lands, under its region count), and a card's overview (and a town card's summary) shows its first sentence (or first words, ending on a
  whole word) with "More" at the end of the line. Short or narrow screens show fewer words to keep "More"
  above the fade. The full text ends with "Less". The armies-sent and
  fighting dashes stay at full strength whatever is selected (the armies-sent dots fade with land that fades).
- **Earlier history tab:** dated entries from before play began; each place name opens its card.
- **Season summaries:** the season overview (Info tab, nothing selected) opens with a headline and two short
  parts, written by Claude (`map/season_summaries.json`, `mapbuilder/summarise_seasons.py`) and marked as an AI
  summary, from each event's fuller summary (not its one-line overview), the season's changes of control and each
  Senate motion in its own words with its outcome. A season runs from the end of one event to the end of the next:
  - Pre-Anvil and At Anvil are each a fold under the headline (closed until tapped, remembered per page), so the
    overview stays short on a phone.
  - **Pre-Anvil:** what happened since the last event and the situation as this one began, from the Winds of War
    and Winds of Fortune published before it: campaigns and territory won or lost, how the last event's
    decisions turned out, threats, and opportunities such as a Sentinel Gate opening;
  - **At Anvil:** only what was decided at the event (Senate, Synod, Conclave, Military Council, elections). How it
    turned out is in the next season's Pre-Anvil. The season's battles and skirmishes are folded under it (below).
  - **Coming events:** dates come from the wiki's Events page, which lists the coming year
    (`mapbuilder/events.py` `event_dates`, stored as `real[i].d`). A season whose event is still to come shows
    its dates and how far off they are (from the viewer's clock) beside the real-world event. Its At Anvil says
    "Still to come", and its summary is written as the season so far; it's rewritten once the event's records
    arrive.
- **Battles and skirmishes:** At Anvil, in the season overview, ends with two folds, "Battles" and "Skirmishes"
  (`mapbuilder/battles.py`, `map/battles.json`, rebuilt with every build). From 384YE they come from the wiki's own
  tables, with no AI: before each event its Winds of War page lists the battle opportunities (objective, location,
  enemy, day) and the skirmishes, the minor conjunctions of the Sentinel Gate (time, size, how likely combat is,
  location, the title responsible, objective). The next season's Winds of Fortune reports how each went: for a
  battle, the Field Marshal and the outcome, or "Not taken" if the generals chose another; for a skirmish, its
  result. Before 384YE the wiki describes battles only in prose, so Claude reads each season's Winds of War and the
  next season's (which report how they went) and lists the battles and named major conjunctions
  (`mapbuilder/early_battles.py`, `map/early_battles.json`, about $3 for all 26 seasons; a season is read again only
  when its pages change); those lists say they were found by AI. The newest season shows "Result not reported yet"
  until the next Winds of Fortune. Places in each row link to their cards; the row's title opens its fight card.
- **Fight cards:** every battle, skirmish and campaign opens a card of its own, from the season's Battles,
  Skirmishes and Military action folds, and from the fighting callouts on a place's page and card ("What
  happened", "Fought here at the … Anvil"). It gives the kind, season and day, a result badge (Imperial victory,
  Partial success, Imperial defeat, Inconclusive, Not taken, Not reported yet, No result recorded, Under way, No fighting
  reported), where (place names open
  their cards) and against whom, then an account written by AI: an overview and **Who fought** (or Who's
  fighting), **Why**, **How it went** (or How it's going) and **Aftermath**, then the wiki's own record (the
  objective and reported outcome, or for a campaign the armies sent and the reports naming it) with links to the
  wiki. The map frames and outlines where it was fought, and keeps those regions in colour while the rest fades. The
  territory is the one its place names in full ("Chalcis Mount, Reikos, Nikal's Redoubt" is Reikos, not Redoubt:
  `foughtIn` in the page, `fought_in` in `mapbuilder/fights.py`), which also decides the pages that list the fight and
  the later reports its account is written from. A
  place's card and page name a battle or skirmish by its card's title, with the wiki's objective beside it in grey.
  A card's title row (with its close button) stays at the top as the card scrolls. Turning a phone or resizing the window brings the card's place, the selected place or the picked nation back
  into the part of the map that shows. A territory split with no majority reads "Divided: 3 of 7 regions held by X"
  ("Mostly held" needs more than half). A page or card never links its own name, even to a namesake elsewhere. A fight's card has no "Open in Info"; Back and place links work as
  in other cards.
  - The accounts (`map/fight_summaries.json`, `mapbuilder/summarise_fights.py`, fetched the first time a fight list
    or card is shown) are written from text `mapbuilder/fights.py` gathers with no AI: the Wind of War section that
    offers the battle or skirmish and the page's opening; the reported outcome; and what pages from the next three
    seasons say about it (paragraphs linking to its section and, for a battle, the next Winds of War on its
    territory). A campaign (a territory in the season's Military action) is written from the season's Winds of War
    sections about that territory, given as its result (scored by mentions of the territory and its regions, since
    reports often name only the regions), the armies sent there, the changes of control, and the next season's Winds
    of War on the territory as later text, with the last report on the territory as background while none is out.
    A long section keeps its first 1,000 words and its ending (`fit`): the wiki gives the result last, under "Game
    Information", and cutting the end off lost it (five accounts said a reported result wasn't known until December 2026).
    Armies sent in a past season with no reported fighting are "No fighting reported" (the map key, fold and callout
    say "Armies sent, no fighting reported"); only the newest season says "not yet reported". Each fight's key is a hash of that text, so its account is written
    again when its result is reported, when later pages mention it, or when its pages are edited: the daily update
    does up to 40 a day and the monthly check the rest. Skirmishes use a lighter effort. All 793 cost $8.88 as one batch.
    "Not reported yet" means the result can still come: a battle or skirmish only until the next event's battles are
    listed, a campaign only in the newest season. After that the badge (and the lists) read "No result recorded",
    whatever an older account says. The prompt treats a battle or skirmish with no outcome as an opportunity on offer,
    never as fought, since the Military Council may have chosen another; such a card's headings are The sides and Result
    (What happened, if not taken) rather than Who fought and How it went.
  - `python3 tests/fight_accounts.py` checks the accounts against their sources with no AI: no-outcome fights told
    as fought, "Not reported yet" long after the report, reported campaigns written as unreported, "No fighting
    reported" where the map marks fighting, results said to be unknown that the report gives, accounts talking
    about their sources, and missing accounts. A problem means rewriting that account, which costs money.
- **Towns and places:** each region has a folded "Towns and places" box (tap to open, one place per line) of its named cities,
  towns, villages and landmarks, in the region panel and card; a territory's regions list shows each region's
  towns. They were read from the territory pages by Claude (`mapbuilder/extract_places.py`, `map/places.json`:
  640 places, about $1.10) and the monthly check re-reads any territory page that changed.
  - Picking a place in a "Towns and places" list opens it as a page in the Info panel (with Back, a breadcrumb,
    its summary, its events for the season in an Events box and earlier ones under Earlier history). A place
    named in running text opens a card instead, a quick look that leaves the page in place.
  - On a phone a card hides the info panel to make room for the map, so its top row says what closing it returns
    to ("Close to return to Kallavesa", or "the map" if the panel was closed); tapping it closes the card.
  - A card's events are in a closed "Events (N)" fold, each with Read more and Read full article, as in the
    panel.
  - Every place has its own card: its kind and region (a link), who holds the region, a short summary written by
    Claude from what the territory page says about it, its region's section of that page, the Senate, Synod and
    Conclave decisions that name it, and dated passages from the later reports that mention it, so a place since
    ceded, rebuilt or lost says so (`mapbuilder/summarise_towns.py`,
    `map/town_summaries.json`, fetched the first time a place card opens; until then the one-line note shows),
    and the events whose pages name it up to the season shown. Events about the place come first, most mentions
    first; round-ups such as election results and judgement lists come after.
  - A place named in any text links to its card. Names aren't linked when they are also a territory, region or
    nation (that link wins), belong to two places, are ordinary words the wiki also writes in lower case (Exile,
    Sanctuary, Rest), or are Anvil (named everywhere as the event). A name people share with a place ("Abigail
    Ashill", "Gancio di Sarvos", marked `sh` by the build) or a hall named like one ("Reumah's Redoubt") isn't linked,
    and doesn't count as the place being named. The build prints how many are linked.
- **Place summaries:** a nation, territory or region opened in the Info panel starts with an **Overview** (what
  the place is, from its wiki page) and a **Key history** (who holds it and the few most important events so far),
  written by Claude (`map/place_summaries.json`, `mapbuilder/summarise_places.py`), marked as an AI summary, with
  a link to the wiki page. The Key history is written from the place's lines in the event summaries, its changes of
  control, and the Senate, Synod and Conclave decisions that name it (or, for a region, any of its towns) in their
  own words (`mapbuilder/sources.py`). Both stay the same whatever season is shown; Key history is folded (tap to read it) in
  the panel and in cards, and in the panel it stays open once you open it.
  A monthly check keeps the histories up to date.
- **Place names in text are links:** in event summaries and control notes, territory, region and nation
  names open a card on the map, beside the panel (across the top of the map on phones, with the info sheet folded down until you close it), with who holds
  it, any fighting and that season's events there; the map moves to it, outlines it with a dashed
  line and fades everything else. A name that starts "The" links in the middle of a sentence too ("the Barrens"), and
  another spelling on the wiki ("Graven March", "Glade of Shadows": `SPELT` in `mapbuilder/events.py` and in the page) links to the place, and puts the event there. The panel is untouched. Close the card (×, Esc or empty map) and the view goes back to where
  it was; "Open in Info" selects it instead (from an event's page, the panel then offers "← Back to" the event).
  A card doesn't link its own name, and a card with more below fades at its foot. Following a place name inside the card opens that place in the card,
  with "← Back to …" at the top to step back through the places you opened, each scrolled to where you left it
  with its folds as you left them. A nation's card has its latest gains and losses in a fold, like its events. The map moves each place into the
  middle of the part you can see beside the card (or below it on phones), sliding past its edges if needed. The card always describes the season on the timeline:
  step or play the timeline and it updates in place.
- **Armies sent and fighting reported:** two marks, intent and results, region by region where the sources say.
  - **Armies sent** (white dashed outline with a thin dark edge, and solid white dots with a thin black edge, about 5px across zoomed in and smaller and closer on the whole map; thin at the home view, heavier zoomed in): where the Military
    Council sent fighting armies at the last Anvil (from the archived orders pages, `army_orders` in
    `mapbuilder/build.py`; billeting, tending the fallen, forced marches and the like are left out). An order that
    names a region ("Secure Beladrarsh") marks just that region when every army sent to the territory names one;
    otherwise the whole territory. Each territory's mark stays until a Wind of War of that season names it, so the map
    goes from intent to results territory by territory as the reports come out. A mark still there at the next Anvil
    stays on that season only, as "Armies sent, no fighting reported" (the build lists these); only the newest season
    says "not yet reported".
  - **Fighting reported** (cross-hatching, with a bold dashed border round each season's whole hatched area,
    neighbouring regions merged; `fightEdge` in data.json): a region changed hands through fighting that season (conquered,
    liberated or lost; a territory-level change counts for all its regions), or a Wind of War that season names it
    and armies were sent into its territory, so defences that held, stalemates and raids count too. Before the
    archived orders pages begin (386YE Autumn) there's no record of where armies were sent, so a report section counts
    by itself when it names an Imperial army, is about fighting (at least four words such as battle, attack or siege),
    and is about the territory: named in its heading, or named (with its regions) more than any other territory and
    at least six times (`report_fighting`; Hahnmark 386YE Spring and Summer, with no change of hands). Sections read
    by hand and found not to be fighting are listed in `control_raw/not_fighting.json`, one season and place each (with `"regions"`, only those regions), and a
    result told in another kind of page (a Wind of Fortune) is pointed to by `control_raw/fought_elsewhere.json`. An
    entry with `"listed": true` is from before the archived orders: armies were there, so the place stays in the
    "Military action" list as "On the move, no fighting reported" (`quiet` in data.json), without a mark on the map. A change a territory page
    dates only by year is listed but never marks a season's fighting. From 384YE each
    season's "<season> winds of war" page is an index of rules and tables beside the reports, so a territory named
    only there isn't counted (`war_reports`). Peaceful changes
    (ceded, assigned, abandoned) and regions a report merely mentions aren't fighting. Battles fought at Anvil itself
    stay in the season panel, off the map.
  - The season overview's Pre-Anvil has a "Military action" fold listing both. Each entry's title (the written
    account's, or "Fighting in …" until it is written) opens its fight card; the place under it opens the place's card.
  - The panel and card list the armies and their orders; the season's Pre-Anvil summary is given the same list
    while none of the season's Winds of War are out.
- **Nations:** picking a nation in the Nations tab or the key moves the map to show all its land as
  large as fits.
- **Loading:** the map says "Loading the map…" until it is ready, and offers "Try again" if its data can't be fetched.
  Summaries and accounts that fail to download are asked for again by themselves, up to six times with longer and
  longer waits and as soon as a lost connection returns (`download` in `template.html`).
- **Wheel and trackpad:** one notch of a wheel is one zoom step; a trackpad's small movements zoom in proportion, a
  pinch on it zooms, and scrolling sideways does nothing.
- **Search** for a nation, territory, region, town, landmark, river or lake, a season ("385YE Autumn" or "autumn 385"), a
  battle, skirmish or campaign (by its account's name or the objective in the season's list), or an event title: places
  and nations first, an exact name before the rest. Words can come in any order, and when nothing matches, names a
  letter or two away are offered ("Did you mean"). A town or landmark (named rivers and lakes are among them) is listed with its region and
  territory, once for each region that has one of that name, and opens as if picked from the region's Towns and
  places. ↑ and ↓ pick a result, Enter opens it (or the first one), Esc closes the list. An event opens on its own in the Info tab (its season,
  summary and full article), with every territory and region it touches listed with what happened there;
  the map frames them all and fades the rest, and picking one opens its card.
- **On phones** the map fills the screen. The season bar is one slim row, ◀ season ▶: tap the season's name for
  a list of every season to jump to (Play and the slider are left to bigger screens). ⌕ opens search and ☰ the map options (with the credits);
  the Key button shows the keys, ending above the info sheet (sideways, side by side); by touch their rows are at least
  24px tall. Tapping a place or nation selects and outlines it and names it in the
  info sheet's title, without opening the sheet; tap the handle for its information (half height, so the map
  stays in view); a search result opens the sheet straight away; drag or tap the handle for full height or to put
  it away, and tap empty sea to clear. On a phone held sideways (any touch screen under 500 px tall, however wide)
  the phone layout stays, with a one-row season bar (phones leave out the year chart); the closed panel is just its handle and title, and it opens
  down the right-hand side instead. On phones the buttons, tabs and handle are at least 44px, and each event count
  has a tap area at least 32px across. Double-tap zooms in one step. Search opens the keyboard on the same tap,
  and results scroll within the space above it. Tablets held upright (up to 860px wide) use the phone's layout too, so
  the map isn't squeezed beside the panel; sideways, and on computers, map and panel sit side by side. When the sheet
  opens over the place picked, the map moves it into what's left of the view (`bringBack`). Everything else works on that
  part too: + and − zoom on its middle, ⌂ fits the whole map into it, a nation or an event's places are framed in it, and
  turning the phone keeps what was in its middle there, also when a card was open during the turn (`camera`, `returnTo`).
- **The phone's Back** (gesture or button, on any touch screen) closes the last thing opened, one press each, in the
  order they were opened: the options or search, the season list, the key, a card (back through the cards before it, then to
  where it was opened from), a page opened from the sheet, the sheet, the place picked. With nothing left open it leaves the page as usual. Each
  tap that opens something adds an entry to the browser's history, and closing something on the page takes its entry
  away again, so no press does nothing. A link someone sent counts as already open: Back from it goes straight back to
  where the link was, unless you've opened something since. A second link pasted into the same tab can be stepped back
  from, to the first one's view, on a computer too. Forward doesn't reopen what Back closed, but still goes on to a page visited after this one. With a mouse, Back leaves the page as before.
- **Tabs:** the Info tab keeps its place, Back trail and scroll while you look at Nations or Earlier history, until you
  pick something there. Stepping through seasons keeps the Nations list where it was. ← and → move between tabs.

- **Keyboard:** Tab reaches the map; with the map focused (click it, or Tab to it) the arrow keys pan.
  Anywhere except while typing, + and − zoom, 0 resets the view, [ and ] step through the seasons and /
  jumps to search. Opening a place from a link moves focus into its card, and closing the card (Esc or ×)
  puts focus back where it was; the panel keeps focus on the same button when it is redrawn. Screen readers hear the season once the timeline settles, the number of
  search results, and what a search result opened; the Play button is named Pause while the timeline plays.
- **Nations key counts:** each nation in the key shows how many regions it holds that season. Above it, the key explains
  the fighting mark, and the armies-sent mark only in seasons that have some.
- **A nation's events** are those on its lands, as counted on the map, and those elsewhere that tell of it: the
  heading gives both numbers ("26 on its lands, 7 elsewhere"), the same in the panel and the card.
- **An event's places** leave out any its page never names, and any that is only part of a person's or building's name
  ("Richard of Holberg"), as its own line there says ("Mentioned in passing: Morrow is not named"). The build works
  them out (`un` on the event, `unnamed()` in `build.py`), and they're off the event, its lit map and the counts.
- **Whose land:** a territory's page and card say whose it is as of the season shown: "Imperial territory", "Today an
  Imperial territory" when the Empire holds less than half of it that season, or for a nation's land the Empire has
  lost, whether it is all, partly or not in Imperial hands.
- **Shareable links:** the address keeps the season, what is open (a place, and a town, landmark, river or lake
  in it; a nation; the Great Sinkhole; or an event), the tab (Nations or Earlier history, with the event, feature or
  nation still behind it), the label mode and the view, e.g.
  `#s=388YE%20Autumn&t=Hahnmark&r=Valasmark&p=Valashal&v=4.33,753,660`. Copy it to share exactly what you see;
  opening it restores the same view, on any screen. An event's link keeps the season the timeline was on: the event
  opens over it with an "Another season" note, as it did when the link was copied. Older links still open: one without `p`, or naming a
  place its region doesn't have, opens the region.

## Where the data comes from

| Layer | Source | How reliable |
|---|---|---|
| Territory outlines | The polygons of the wiki's clickable Gazetteer map | Exact copy |
| Region positions | The name labels on the wiki's hand-drawn territory maps, read by eye | Good: 293 of 306 placed from a label |
| Region borders | Each territory outline divided around those label positions | **Approximate.** The wiki has no border data |
| Events | 1,970 dated archive pages, placed by the territories and regions they link to or name in the text (ignoring people's surnames, donors, sponsors, senators' titles and rosters; region names that usually mean something else, like Terunael, count only beside their territory). Senate, Synod and Conclave session pages are placed decision by decision, by the territories, regions and towns each decision's own text names (`decision_index` in `mapbuilder/events.py`), and `events.json` records which decisions name which territory | Mechanical |
| Control over time | Read out of the Winds of War reports and territory pages | **Interpretation**, see below |

Thirteen regions had no usable label (Ayereed and the Mountains of the Moon have no map;
Crucible in Madruga is not on its map) and are placed by compass words in their description
or simply spread out. The page says so when you select one.

### Control over time

Who held each region, season by season, was extracted by reading prose: the outcome sections
of the Winds of War pages for every event, and the history sections of the territory pages.
The raw extractions are in `control_raw/`, one file per era plus one for the territory pages.

- 574 entries from the reports, plus the territory pages' own histories: changes of control, plain
  statements of who held what, and territory-level statements that are listed but not painted
  onto individual regions.
- Every entry names its source page, and the page links to it.
- Entries the sources leave unclear are marked uncertain.

Each region starts with the holder its first report gives for it: a change says who held the
region before it, and a plain statement says who holds it. Where that disagrees with the
territory as a whole (Holberg's walls, Greensward in Mournwold and so on), the region keeps its
own record, and loose whole-territory statements such as "Karsk is Varushkan" do not paint over it.
A whole-territory statement that doesn't say which regions it covers ("the Druj regain the east")
is listed but not painted. When the territory page and a campaign report date the same change
differently, the report wins.

When the Senate gives a territory to a nation (`nation_history.json`: Spiral to Urizen and later
the League, Skarsind to the Imperial Orcs, Ossium to Varushka, Mareave to the Imperial Orcs,
Sarangrave to Urizen), the regions the Empire already holds there pass to that nation from that
season, and a report's bare "the Empire" means whichever nation the territory belonged to then.

Known gaps the sources do not resolve include what happened to Greenwall after it was conquered,
Liathaven between 381YE and 384YE, and the per-region picture at the very start where no report
names a region. Treat the earliest seasons as the least certain.

### Atlas checks

Every build runs `mapbuilder/checks.py` and writes the results to `checks.md` (and `checks.json`).
It fails on anything that probably makes the map wrong:

- a control record naming a territory or region the map doesn't have;
- a place with no known holder today, or none in any season, or a holder with no legend entry;
- a report saying someone held a region (or territory) just before a change, when the map shows
  someone else then (checked for every report, not only the first: 245 region changes);
- two reports giving the same region different holders in the same season;
- a missing season, or pages dated outside the timeline.
- a river with a gap, a loose end, a sharp kink, a hook or a crossing, or lakes overlapping (see Rivers and lakes).

It warns about things that may be missing: regions positioned by guesswork rather than a wiki map,
Winds of War attached to no place, holders known only from today's territory page with no date,
changes a territory page dates only by year, and "the Empire" with no nation where the territory
has one. Explained exceptions, each with its reason, are in `checks_accepted.json`; today there are
11 (the Mountains of the Moon have no region map, and six reports describe a partial occupation
or a change undone between summits). The daily update flags failures on its run; an update from the
scheduled Claude task is refused if it adds a failure.

Seasons within an Imperial year run Spring, Summer, Autumn, Winter. In real life each year's
events open with a Winter Solstice, which closes the previous Imperial year: the wiki counts
Winter Solstice 2014 as the fifth Empire event and Spring Equinox 2014 as the sixth. That pattern
holds before and after the pandemic.

### Checked against the wiki's own maps

The wiki has two dated territory maps: "End of Winter 378YE" (Map-tactical2-y3e1) and
"The Empire, Spring 381" (Map-tactical-MASTER-IC-01). The atlas agrees with both on which
territories were Imperial and who held the rest. Ossium isn't drawn on either map, so it can't be
compared. They also settled one conflict between sources: Nitrost in Karsk returned to Varushka in
378YE Winter, recorded in `control_raw/corrections.json`. That file also holds changes found by
reading the sources when the checks flagged them: Deer's Folly in Hercynia held by the vallorn
throughout, Crowslook and Branoc retaken by the Golden Axe in 379YE Winter, Dogri Thulebane's
Winterfolk rebels holding Crow's Ridge 379YE Winter to 381YE Spring, Miechernya ceded to the Thule in
383YE Winter, the Jotun sweep of Liathaven in 384YE Winter, Ribeira back in Jotun hands by 387YE
Summer, the Senate's assignments of Holberg to the League (379YE Spring) and Ossium to Varushka (382YE Winter) after
conquests by several nations' armies, and the Bleaks ceded to the Karass by the treaty the Senate ratified in 388YE
Autumn. A high-confidence correction there outranks a territory page that hasn't caught up (The Barrens page still
gives the Bleaks to Dawn). The accuracy review of December 2026 also moved Sobral Grasses' liberation to 378YE Spring
and the Sarangrave and Feroz assignments to the summits that passed them, and corrected who took Holberg, Skarsind,
Grey Fens, Reinos and Ossium.

Ayereed's regions are read from "Ayereed regions.png", which appears on other pages rather than
Ayereed's own. Madruga's are from "Madruga Made Anew.png", the post-blight map that adds the
Crucible, and Otkodov's three outline parts are its regions Nithoggir, Urdur and Sküld. The Mountains of the Moon have no region map anywhere on the wiki, so they stay
placed by the compass directions in their descriptions.

### Territories with no page of their own

Eight territories on the wiki's map have no page: Tathar, Raineach and Shayeel (the Grendel lands
of Attar), Shavronne, Veroigne and Kalino (the Iron Confederacy, which conquered Kalino from the
Lasambrian orcs by 379YE Winter and calls it Arbonne), and Bryadvik and Fjorknae (Jotun). Their
holders come from the Bay of Catazar and Sea of Snow pages and the campaign reports, and are
recorded in `control_raw/outlying.json`.

Holder colours are kept in `holder_colours.json`, so a nation keeps its colour when new holders
appear.

### Tsirku

Wintermark began exploring Tsirku, the frozen wasteland north of Sermersuaq, in 388YE. The wiki's
own map stops short of it, so its outline and three regions (Warriors' Gate, an unnamed region and
the unexplored north) are hand-drawn estimates from the reports, kept in `extra_territories.json`
and drawn with a dashed border. Only the southern edge follows real borders. Nobody holds it yet.
Selecting it shows a dated exploration log with links to the source reports, and every dated page
that mentions Tsirku is placed on it.

### The Covid break

The Covid lockdown fell between 383YE Autumn (Autumn Equinox 2019) and 383YE Winter. That
summit's Winds of War were written in March 2020, a couple of weeks before lockdown, and it
finally ran as Winter Solstice 2022. No events ran in 2020 or 2021 and in-game time paused, so
real and in-game years drift apart by two:

| | Winter Solstice | Spring to Autumn |
|---|---|---|
| Up to 2019 | in-game year + 1637 | in-game year + 1636 |
| From 2022 | in-game year + 1639 | in-game year + 1638 |

The timeline marks the break and shows the real-world event for every season. The naming rule
agrees with all 31 wiki event pages that state their in-game season, and with the 4 that give
their running number.

### Accuracy of the written summaries

The texts Claude writes (event summaries, fight accounts, town entries, place overviews and key histories, season
recaps) are checked against the wiki, not just for how they look. The December 2026 audit (issue #28) checked 1,002
records with the AI checker: every recap and place history, every rewritten fight and event, and a quarter of towns and
overviews. Of the 698 problems it flagged, a reviewer found 182 real against the wiki (pinned as corrections and
rewritten), 146 false alarms and 370 trivial; the working files are in `review/triage/`.

- **Sources:** each is written from primary text: the page itself, and for places, towns and recaps the Senate, Synod
  and Conclave decisions in their own words (`mapbuilder/sources.py`). Summaries built only from other summaries lost
  precision at each step ("much of Spiral" became "Druj seize Spiral"), and a town or place missed decisions that
  changed it. Event summaries and fight accounts are also told which nation each army they name belongs to
  (`armies_block`, from the wiki's army pages), because reports seldom say and the writer guessed: "the League's
  Seventh Wave", which is Highguard's. That isn't part of a text's key, so adding it made nothing due to be rewritten.
- **Rules in every prompt:** keep scope exact (a region isn't the territory, "much of" isn't all), keep the source's
  verbs and certainty, only passed motions happened, copy names exactly, and describe as current only what the latest
  material supports.
- **Review log** (`review/log.json`, `mapbuilder/review.py`): every check of a record, by hand or by AI, with the hash
  of the text checked, its status (verified, minor only, correction needed) and each finding with the wiki's words.
  The first hand review (December 2026, 60 records drawn at random, `review/samples/seed28.json`, plus the 12 named in
  issues #16-27) found 9 of the 60 with a major error, most of them from missing sources; recaps and towns were worst.
  `python3 -m mapbuilder.review stats` sums it up.
- **AI checking pass** (`mapbuilder/verify.py`, results in `review/verify.json`): each record and the request it was
  written from go to Claude, which lists every claim that is overstated, unsupported, contradicted (including by a
  later item) or misspelt. A text is checked once, and again only when it's rewritten. Run from the "Summarise
  events" workflow with `what: verify` (`scope: sample` for the reviewed records, or types and a share, such as
  `recap,fight` or `event:0.25`, or the newest seasons' unchecked events up to a cost in dollars, `event:newest:6`;
  run it again to carry on from there; `tests/verify_newest.py`). Every problem it finds is read against the wiki before anything is fixed.
  The December 2026 run over 185 event summaries raised 350 problems: 84 were real (in 61 summaries), 248 true enough
  to leave and 18 false alarms. Those sentences were corrected in `summaries.json` by hand, with no paid rewrite, and the
  verdicts are in the review log. An event that is ever written again should be read against its entry there.
  The daily update checks up to 15 new or rewritten fight accounts, towns, places and recaps; the monthly check
  verifies what it rewrote. Texts no pass has checked as they now stand are marked "unchecked"
  (`python3 -m mapbuilder.verify --mark-unchecked`, free), so the daily run never works through that backlog at full
  price; sampled passes pick from them. Mark them again after any run that rewrites many at once: the December 2026
  rewrite wasn't, and the daily run spent about $0.60 a day on it, with 1,060 texts ($50) still queued. On the hand-reviewed sample the checker flagged 15 of the
  16 records with a major error, and found real errors the hand review had missed, mostly in recaps.
- **Pinned corrections** (`summary_corrections.json`): `{record id: [{fact, source, expect}]}`. A checked fact goes
  into that record's prompt and its key, so it's rewritten with it and keeps it on every later rewrite; `expect` is a
  phrase the text must then contain.
- **Free checks** (`python3 tests/summary_checks.py`, writing `summary_checks.md`, run after every summary run): name
  words a text uses that its sources never do ("the Pipe" for "the Piper"), recap headlines that take a whole
  territory when only some regions changed hands, passed motions ceding land with no change of control, lines that
  give a territory to someone who held little of it that season, armies given to a nation that isn't theirs, and pinned
  corrections a text has lost. It only sees an army given away outright ("the Dawnish army the Granite Pillar"), not
  one filed under another nation's line; reading every such line in December 2026 found about 20 more, now corrected.
  It also counts records written from older sources. `tests/fight_accounts.py` does the
  same for fight accounts.

## Rebuilding

```
python3 -m mapbuilder.geometry    # territory outlines from the Gazetteer page
python3 -m mapbuilder.regions     # region lists from territory pages
python3 -m mapbuilder.partition   # region cells from map/region_labels.json
python3 -m mapbuilder.events      # dated pages tied to places
python3 -m mapbuilder.build       # data.json and index.html
python3 -m mapbuilder.build --summaries  # straight after a build, when only summaries.json changed: a second or two
```

`--summaries` rewrites only `map/summaries/` and the summaries' checks, and does a whole build instead if a rewritten
summary changes where an event counts. The daily update uses it; `python3 tests/repack.py` checks it leaves exactly
what a whole build would. On a phone, the info sheet's contents are built when it opens, not while it is closed
(`freshPanel`), and the contents of long folds when they are opened (`fillOnOpen`).

Requires the archive in `wiki/` and `data/`, plus `numpy` and `opencv-python-headless`.
Rivers and lakes are rebuilt only when needed, from the illustrated map: `python3 -m mapbuilder.water IMAGE`
(also needs `scipy` and `Pillow`, and the wiki's Mareave, Skallahn, Salt Flats and Ulnak maps in the same folder, as
`scraper` caches them in `.cache/images`); the build just reads and checks `map/water.json`.
`region_labels.json` and `control_raw/` are hand-read inputs; edit them to correct the map.

## Licence

- Event titles and excerpts are text by Profound Decisions under
  [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), as for the rest of the
  archive (see `wiki/LICENSE.md`).
- Territory outlines and region positions are derived from the wiki's map art. The wiki's
  [terms](https://www.profounddecisions.co.uk/empire-wiki/Terms_and_conditions) keep game art
  with its artists and allow non-commercial reuse, so that part of the data is **not** under
  CC BY-SA: use it non-commercially and credit Profound Decisions and the map artists.
- No map image from the wiki is included here.

## Roadmap

- **Faster panning on phones:** fading the land as well as the outer map costs about 7 ms a frame on a slowed phone (about 41 ms against 34). Leaving the territories unfaded except in the north-west, where the fade reaches them, would win most of it back with no visible change.

- **Context-aware name linking** (a lot of work): links are found by matching names, so a name that is both a
  place and something else either gets a wrong link or none. Exile, Sanctuary and Rest are never linked; a person
  or ship sharing a town's name would be linked to the town; names shared by two places aren't linked at all.
  The fix is to decide each mention from its sentence: a model marks the place mentions in every summary and
  event text when it's written (or in one pass over the existing ~2,000 events and ~700 summaries), giving the
  place each one means, and the page links only those. It needs a pass over everything already written and a
  check on each new text, so it's costed when it's taken on.
- **This season box** (planned for next month, when there is more API credit): a third box under Overview and
  Key history, summing up everything a place saw in the selected season. 3,255 place-and-season pairs have two or
  more events (1,581 have four or more); where there is only one, its own line would be shown. Options and rough
  costs: a cheaper model for all of them (about $4–6); the current model only where there are four or more events
  (about $10–12); no AI, just the place's own event lines (free); or the current model for all (about $20–25,
  which needs the $95 cap raised).

