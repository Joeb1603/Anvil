"""Checks the drawn coastlines for slivers: thin strips of sea (or of land) between the lands beyond the Empire, our territories
and the edge of the square, which show as stray lines of sea when zoomed in.

    python3 tests/coast.py [OUT.png]      # exits 1 if any strip is longer than LONG units; draws them in red

It rasterises what the page draws (the square as sea, the lands beyond on top, then every territory) at 2 px per
unit and looks for sea that a disc DISC units across can't fit into.
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

MAP = Path(__file__).resolve().parent.parent / "map"
JOINED = ["Fjorknae"]
SCALE, DISC, LAND, LONG = 2, 8, 5, 12  # px per unit; sea narrower than DISC units (~4.5 miles), or land narrower than
# LAND, isn't real: a strip of either longer than LONG units is a sliver


def main(argv):
    w = json.loads((MAP / "world.json").read_text()); d = json.loads((MAP / "data.json").read_text())
    x0, y0, x1, y1 = w["box"]
    W, H = int((x1 - x0) * SCALE) + 1, int((y1 - y0) * SCALE) + 1
    def raster(polys, evenodd):
        m = np.zeros((H, W), np.uint8)
        for p in polys:
            a = [np.round((np.array(p) - [x0, y0]) * SCALE).astype(np.int32)]
            if evenodd: one = np.zeros_like(m); cv2.fillPoly(one, a, 255); m ^= one
            else: cv2.fillPoly(m, a, 255)
        return m
    lands = raster(w["lands"], True)
    terr = raster([p for t in d["territories"] if not t.get("sea") for p in t["polys"]], False)  # sea territories are sea
    seat = raster([p for t in d["territories"] if t.get("sea") for p in t["polys"]], False)
    sea = ~((lands & ~seat) | terr) & 255  # painted as the page does: the square, the lands, then every territory
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (DISC * SCALE + 1, DISC * SCALE + 1))  # odd, so it is centred
    thin = sea & ~cv2.morphologyEx(sea, cv2.MORPH_OPEN, k)
    thin[:3], thin[-3:], thin[:, :3], thin[:, -3:] = 0, 0, 0, 0  # the square's own edge, where lands end exactly on it
    land = lands & ~seat & ~terr  # the lands beyond, where they show
    kl = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (LAND * SCALE + 1, LAND * SCALE + 1))
    thinl = land & ~cv2.morphologyEx(land, cv2.MORPH_OPEN, kl)
    bad = []
    for what, m in (("sea", thin), ("land", thinl)):
        n, lab, st, cen = cv2.connectedComponentsWithStats(m)
        bad += [(what, round(cen[i][0] / SCALE + x0), round(cen[i][1] / SCALE + y0), round(max(st[i, 2], st[i, 3]) / SCALE))
                for i in range(1, n) if max(st[i, 2], st[i, 3]) / SCALE > LONG]
    for r in w["lands"] + [p for t in d["territories"] if t.get("sea") for p in t["polys"]]:  # spikes draw as stray ticks
        for i in range(len(r)):
            a, b, c = np.array(r[i - 1], float), np.array(r[i], float), np.array(r[(i + 1) % len(r)], float)
            u, v = a - b, c - b
            if np.linalg.norm(u) and np.linalg.norm(v) and u @ v / (np.linalg.norm(u) * np.linalg.norm(v)) > 0.985:
                bad.append(("spike", round(b[0]), round(b[1]), round(min(np.linalg.norm(u), np.linalg.norm(v)))))
    # places the community map joins to the land beyond (not islands): a stretch of their coast must meet it
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    L = Polygon()
    for r in w["lands"]:  # even-odd, as the page draws them: rings inside rings are holes
        L = L.symmetric_difference(Polygon(r).buffer(0))
    for name in JOINED:
        t = next(t for t in d["territories"] if t["name"] == name)
        shared = unary_union([Polygon(p).buffer(0) for p in t["polys"]]).boundary.intersection(L.buffer(1.5)).length
        if shared < 15:
            bad.append((f"join: {name} is an island; the community map joins it to the land beyond", 0, 0, round(shared)))
    if len(argv) > 0:
        vis = np.full((H, W, 3), 245, np.uint8); vis[sea > 0] = (226, 207, 193); vis[lands > 0] = (215, 228, 236)
        vis[terr > 0] = (170, 170, 170); vis[cv2.dilate(thin | thinl, np.ones((5, 5), np.uint8)) > 0] = (0, 0, 255)
        cv2.imwrite(argv[0], cv2.resize(vis, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA))
    for what, x, y, L in sorted(bad, key=lambda b: -b[3]):
        print(f"  {what}" if what.startswith("join") else f"  {'spike' if what == 'spike' else 'sliver of ' + what} {L} units long at ({x}, {y})")
    print(f"coast: {len(bad)} slivers (sea thinner than {DISC} units or land thinner than {LAND}, longer than {LONG})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
