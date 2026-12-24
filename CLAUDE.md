# Working on this repository

An archive of the Empire LARP wiki (`scraper/`, `wiki/`) and the Empire Atlas, an interactive map
(`mapbuilder/`, built into `map/`, published at test.joe-bainbridge.com). `README.md`, `map/README.md` and
`tests/ui/README.md` describe how everything works; read them first.

## Workflow
- Work on a branch and open a pull request into `main`.
  - Codex reviews each new pull request by itself. Wait for its review, then fix what it finds and reply on each
    comment.
  - Codex doesn't always review new commits by itself. After pushing fixes, if it hasn't reviewed the latest
    commit, comment `@codex review` to ask again. Repeat until it raises nothing new.
  - If Codex says it has run out of usage, have a fresh Claude reviewer, one that didn't write the change, review the
    pull request instead, and handle its findings the same way. A slow Codex isn't out of usage: wait for it.
  - Merge without asking once both reviews are clean and the tests pass (see Testing). The two reviews are Codex's (or
    the fresh reviewer's) and your own reading of the whole diff.
- Never name AI models in commits, code or docs.
- After changing the atlas:
  - run `python3 -m mapbuilder.build`, which must report 0 failures;
  - once it is merged, check the "Publish atlas" Pages run succeeds;
  - republish the private artifact https://claude.ai/artifact/8hmWmMBvVJ2qV6tb2Jq6rM from
    `python3 -m mapbuilder.build --artifact <dir>`, sending `data.json`, plus `place_summaries.json` and
    `summaries/*` when they change, as extra files.
- Keep `map/README.md` up to date with every feature change.

## Content, data and money
- Wiki images belong to their artists: view them, never commit or embed them. Keep music out of the repo.
- The Anthropic API key lives only in the `ANTHROPIC_API_KEY` repository secret, so summaries run in GitHub
  Actions.
- Summary spending is capped at $95 per allowance (`mapbuilder/summarise.py` BUDGET, counted by `used()` from
  `allowance_from` in `map/summaries_cost.json`). The first $95 ran out at $80.85; the user started a fresh $95 in
  December 2026. Only the user starts a new allowance.
  - They run automatically: the daily "Update from the wiki" summarises new and edited events (at most 60 a
    day) and fights (battles, skirmishes, campaigns) whose sources changed (at most 40 a day), and the monthly "Check place summaries" writes new places, re-checks histories and writes the
    summary of any new season, and re-reads changed territory pages for their towns and
    their summaries, and catches up the fights and the battles before 384YE.
  - A Claude session shouldn't start extra runs by hand (a backlog, a full rerun, a new prompt that redoes
    everything) without asking first, because those can cost several dollars at once.
- Roadmap (`map/README.md`): the "This season" box, planned for when there's more API credit; context-aware
  name linking.
- The coastlines beyond the Empire are traced from a community map, with its maker's permission: coastlines
  only, never the image (`mapbuilder/coast.py`).

## Settled design decisions (don't reopen them without asking)
- **Labels:** Auto changes by zoom (nations, then territories from k 2.2, then regions from k 4.5). Nations shows
  only nation names, plus the names of territories no one holds (Tsirku). None shows no lines and no names.
- **Imperial names come first.**
  - Imperial nations are always named; small text is fine.
  - A name may spill over a border if it's obviously its own.
  - Names never move while panning: they scroll off with the map.
- **Nations key:** stays translucent, and names show through it.
- **Event counts:** sit beside their name and on that nation's own land wherever there's room (another nation's land
  only as a last resort), never on another name, and stay visible whatever is selected.
- **Phones:**
  - tapping the map selects without opening the info panel;
  - no year chart;
  - the season bar is ◀ season ▶ (tap the season for a list), with no Play or slider.
- **Place summaries:** Overview plus a folded Key history, in both the panel and the card.
- **Fights:** the season's lists stay lists (places link to their cards); each battle, skirmish or campaign opens
  its own card with Who fought, Why, How it went and Aftermath.
- **Nation colours** follow the wiki's costume guides (see `map/README.md`); colour-blind mode swaps in a set
  where any two nations stay apart. After any colour change, run `python3 tests/colours.py`.

## Testing (see tests/ui/README.md)
- Test the way a person uses it.
  - Use real clicks and taps, not the `window.__atlas` helpers.
  - Test the moments around a change: a card or event open, a phone turned sideways, a panel open.
  - Look at every screenshot after every action, asking "would someone using this be happy right now?"
- Before calling a change done, run `node tests/ui/tour.js <dir>` and read every screenshot in full (not only the
  new part, and never only as thumbnails), then `node tests/ui/explore.js <dir> 30 <seed>` with several seeds and
  `node tests/ui/card_links.js`. Check each run actually wrote its report.
- Read each screenshot as the person would (see tests/ui/README.md): say what they're looking at and expect, check
  the map, card, panel and title agree, then the layout. Look at whole screens, and at chains of links, not single
  hops.
- After any change to the fight prompt, or any fight summary run, run `python3 tests/fight_accounts.py`, and read a few
  cards of each result against the wiki: check what an account says, not just how it looks.
- After any change to what a summariser is given or told, or any summary run, run `python3 tests/summary_checks.py` and
  read what it lists; check each new kind of text against the wiki (see "Accuracy of the written summaries" in
  `map/README.md`), log what you check in `map/review/log.json`, and fix a wrong fact at its source or with a pinned
  correction (`map/summary_corrections.json`), never from another summary.
- After any change to rivers or lakes, run `python3 tests/water_places.py`, and sweep the whole illustrated map in tiles
  (not just the blue: some water is drawn in black ink, or hidden under names and trees).
- After any change to how the map pans or zooms, run `node tests/ui/gestures.js <dir>` (a slow phone).
- After any change to what the map draws or how it's styled, run `node tests/ui/canvas_match.js <dir>`: phones show a
  canvas drawing of the map, which must draw the new thing too.
- After any coastline change, run `python3 tests/coast.py` and read zoomed close-ups all round the coasts
  (`tests/ui/coast_zoom.js`), light and dark; slivers only show zoomed in.
- When the user finds a problem, fix it, then work out why testing missed it and improve the tests to match.
