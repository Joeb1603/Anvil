# Browser checks for the atlas

Playwright scripts that drive the built page (`map/index.html`) and check behaviour a glance at a screenshot
misses. Serve the map first, then run a check:

    cd map && python3 -m http.server 8767 &
    node tests/ui/card_links.js            # exits non-zero if anything fails

- `card_links.js` opens the card for every territory and Imperial nation, on a desktop and a phone screen,
  follows every place link in it, and checks that the card shows the place clicked, that the place is
  outlined, sits inside the visible part of the map (not under the card or sheet), is roughly centred and big
  enough to see, and that the card's Back button returns to the card before. About 1,700 checks, a few minutes.

The page exposes `window.__atlas` for these scripts: `view(k, cx, cy)`, `setSeason(i)`, `select(t, r)`,
`pickNation(id, from)`, `peek(target)`, `closePeek()` and `labels()` (a report of the last name placement).
