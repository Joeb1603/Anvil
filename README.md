# Anvil

Tools for building a personal, offline markdown archive of the
[Empire wiki](https://www.profounddecisions.co.uk/empire-wiki/Main_Page), sorted into
in-character, mixed and out-of-character material and fully indexed.

The wiki's text is written by Profound Decisions and licensed under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), as set out in the wiki's
[terms](https://www.profounddecisions.co.uk/empire-wiki/Terms_and_conditions). The archive in
`wiki/` is shared under the same licence; see `wiki/LICENSE.md` for attribution and the list
of changes. Art and music are excluded from that licence, so images appear only as links and
pages carrying songs appear as a title and a link.

## Empire Atlas

`map/index.html` is an interactive map with a timeline, built from the archive, published at
<https://test.joe-bainbridge.com> by `.github/workflows/pages.yml` on every push to `main` that
touches `map/`: who held each
territory and region season by season, and what happened where. See `map/README.md` for how it
is made and how far to trust each layer.

## Automatic updates

Nothing needs doing by hand.

- **Archive and atlas events:** `.github/workflows/update.yml` checks the wiki every morning
  (04:17 UTC). It runs on Mondays, and on any day while a summit is approaching, which it detects
  from new Winds of Fortune or Winds of War pages in the last three weeks. It downloads only pages
  edited since the last run, rebuilds the archive and the atlas, commits to `main` and republishes
  the site. Run it by hand from the Actions tab with "Run workflow".
- **Everything that needs reading or looking:** a Claude scheduled task runs on Mondays and
  Thursdays. It runs `python3 -m mapbuilder.audit`, which lists:
  - Winds of War reports not yet read into `map/control_raw/`;
  - regions with no map position (new or renamed), and territory region maps redrawn since they
    were last read;
  - images uploaded to the wiki since the last check, with the pages that use them;
  - unfamiliar place names that keep turning up in recent reports.

  The task reads the reports, looks at the maps and images (with `python3 -m mapbuilder.imagetools`,
  which adds a reading grid), and updates the control history, region positions and
  `map/extra_territories.json`. It pushes a `claude/atlas-*` branch, and
  `.github/workflows/apply-update.yml` merges it into `main`, rebuilds the atlas, and only if the
  build reports no problems and the atlas checks (`map/checks.md`) find no new failure pushes the
  result, republishes the site and deletes the branch. The task also works through anything the
  checks list. A
  failed check leaves `main` untouched and GitHub emails the owner. On days with nothing new, the
  task stops straight away.

## Event summaries

Written by Claude via the `ANTHROPIC_API_KEY` repository secret (Settings → Secrets and variables →
Actions). Run the "Summarise events" workflow from the Actions tab: `limit 20, mode direct` for a
pilot, then `limit 0, mode batch` for everything (half price). After that the daily update summarises
new and edited events. `python3 -m mapbuilder.summarise --dry-run` shows what would be sent and the
estimated cost; the script refuses to go past $95 of recorded spending in the current allowance (a fresh $95
started in December 2026; `allowance_from` in `map/summaries_cost.json`).
Place summaries: `python3 -m mapbuilder.summarise_places` writes two short texts for every nation, territory and
region to `map/place_summaries.json`: an Overview (what the place is, from its wiki page) and a Key history (who
holds it and the few most important events, from the event summaries and the control history), under the same
$95 cap. Run it with the same workflow and `what: places`. The "Check place summaries" workflow runs on the 1st of
each month: it writes new places and re-checks the history of places with new events, keeping it word for word
unless something major happened (usually well under $2 a month).

Season summaries: `python3 -m mapbuilder.summarise_seasons` writes, for each season, a headline and two
short parts to `map/season_summaries.json`: **Pre-Anvil** (what happened since the last event and the
situation going in, from the Winds of War and Fortune published before the event and the changes of control
they report) and **At Anvil** (only what was decided at the event; how it turned out is the next season's
Pre-Anvil). About $1 for all of them, a couple of cents for a new season. The monthly "Check place
summaries" workflow does this; `what: seasons` in the "Summarise events" workflow runs it by hand.

Towns: `python3 -m mapbuilder.extract_places` reads each territory page's regions and points of interest and
lists the named cities, towns, villages and landmarks in each region to `map/places.json` (about $1.10 for all;
a territory is only read again when its page changes). The monthly check runs it; `what: towns` runs it by hand.
`python3 -m mapbuilder.summarise_towns` then writes a two- or three-sentence summary of each place from what its
territory page says about it, to `map/town_summaries.json` (about $2–3.50 for all of them; `what: town-summaries`).

Battles, skirmishes and campaigns: `python3 -m mapbuilder.early_battles` finds the battles before 384YE in the
Winds of War prose (`map/early_battles.json`, about $3 for all), and `python3 -m mapbuilder.summarise_fights` writes
an account of each fight (who fought, why, how it went, what it changed) to `map/fight_summaries.json` from the
text `python3 -m mapbuilder.fights` gathers (about $19 for all 710 as a batch). The daily update writes up to 40
fights a day whose sources changed; the monthly check does the rest; `what: early-battles` and `what: fights` run
them by hand.

`map/summaries.json` is the master copy; each build splits it into `map/summaries/` (an index plus one
file per season), which is what the page downloads.

## Usage

```
python3 -m scraper.run               # full run: discover, fetch, classify, render, index, verify
python3 -m scraper.run --skip-fetch  # re-sort and re-render from the local cache
python3 -m mapbuilder.run            # rebuild the atlas from the archive
python3 -m mapbuilder.audit          # what the scheduled task should look at next
python3 -m scraper.package           # zip the complete archive, song pages included
```

Requires Python 3.10+ with `requests`, `beautifulsoup4`, `lxml`, `markdownify` and `PyYAML`.
The fetch is single-threaded at about two requests per second and resumes where it stopped.

## Output

```
wiki/
  README.md                       master index
  in-character/<topic>/…          setting material: winds of war and fortune, history, nations, religion
  mixed/<topic>/…                 lore that carries game rules: rituals, items, titles
  out-of-character/<topic>/…      rules, events, costume, game design
  indexes/                        A–Z, by class, by category, by event, chronological lists, redirects
data/
  manifest.json                   every page and redirect on the wiki
  pages.json                      per-page metadata and classification
  wikitext/                       raw wiki source for every page and template
local-only/                       complete copies of pages that hold songs (not committed)
```

Each markdown file starts with front matter: title, source URL, class, topic, categories,
event, last-edited time and revision, and any redirect aliases.

## Changing how pages are sorted

Every decision lives in `scraper/classification.yaml`. A page takes the first rule that lists
one of its categories. Edit the file and run with `--skip-fetch`.

## Pipeline

| Stage | Module | Result |
|---|---|---|
| Discover | `scraper/discover.py` | `data/manifest.json` |
| Fetch | `scraper/fetch.py` | `.cache/pages/` (rendered HTML and wikitext per page) |
| Classify | `scraper/classify.py` | `data/classification.json` |
| Render | `scraper/render.py` | `wiki/<class>/<topic>/*.md`, `data/wikitext/` |
| Index | `scraper/index.py` | `wiki/indexes/`, `wiki/README.md`, `wiki/LICENSE.md` |
| Verify | `scraper/verify.py` | `data/verify_report.json` |
