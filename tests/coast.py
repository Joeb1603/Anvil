"""Checks the drawn coastlines for slivers: thin strips of sea (or of land) between the lands beyond the Empire, our territories
and the edge of the square, which show as stray lines of sea when zoomed in.

    python3 tests/coast.py [OUT.png]      # exits 1 if any strip is longer than LONG units; draws them in red
    python3 tests/coast.py --compare COMMUNITY_MAP.jpg OUT.png   # our outlines over that map, to check by eye

It rasterises what the page draws (the square as sea, the lands beyond on top, then every territory) at 2 px per
unit and looks for sea that a disc DISC units across can't fit into.
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

MAP = Path(__file__).resolve().parent.parent / "map"
ISLANDS = ["Fjorknae"]  # the wiki: "what looks to be a huge island", across the Blood Straits
TOUCH = [("Sea of Snow", "Tsirku")]
# each territory's border with the lands beyond, in units, as checked against the community map (2026-12-01)
SHARED = {"Ayereed": 202, "Fjorknae": 0, "Forest of Ulnak": 178, "Hordalant": 153, "Kalino": 157, "Liathaven": 107,
          "Mareave": 172, "Mountains of the Moon": 152, "Ossium": 112, "Otkodov": 222, "Reinos": 410,
          "Salt Flats of Sanath": 126, "Sarangrave": 94, "Shavronne": 120, "Tromsa": 33, "Tsirku": 420, "Veroigne": 267}
SCALE, DISC, LAND, LONG = 2, 8, 5, 12  # px per unit; sea narrower than DISC units (~4.5 miles), or land narrower than
# LAND, isn't real: a strip of either longer than LONG units is a sliver


def compare(img_path, out):
    """Our outlines (black) and the lands beyond (blue) over the community map, lined up as mapbuilder.coast does.
    For checking by eye only: the result goes to a scratch folder, never into the repo or onto the page."""
    sys.path.insert(0, str(MAP.parent))
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    img = cv2.imread(img_path); H, W = img.shape[:2]
    lab = json.loads((MAP / "coast_labels.json").read_text()); d = json.loads((MAP / "data.json").read_text())
    w = json.loads((MAP / "world.json").read_text()); terr = {t["name"]: t for t in d["territories"]}
    src, dst = [], []
    for n, (gx, gy) in lab["territories"].items():
        if n in terr:
            c = unary_union([Polygon(p).buffer(0) for p in terr[n]["polys"] if len(p) > 2]).centroid
            src.append([gx * W / 100, gy * H / 100, 1]); dst.append([c.x, c.y])
    A = np.linalg.lstsq(np.array(src), np.array(dst), rcond=None)[0].T
    x0, y0, x1, y1 = w["box"]; S = 2
    M = A * S; M[:, 2] -= [x0 * S, y0 * S]
    can = cv2.warpAffine(img, M, (int((x1 - x0) * S), int((y1 - y0) * S)), borderValue=(255, 255, 255))
    P = lambda p: [np.round((np.array(p) - [x0, y0]) * S).astype(np.int32)]
    for r in w["lands"]: cv2.polylines(can, P(r), True, (200, 60, 0), 3)
    for t in d["territories"]:
        for p in t["polys"]: cv2.polylines(can, P(p), True, (0, 0, 0), 2)
    cv2.imwrite(out, can)
    print(f"compare: {out} (scratch only; never commit or publish it)")
    return 0


def main(argv):
    if argv[:1] == ["--compare"]:
        return compare(argv[1], argv[2])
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
        from shapely.geometry import Polygon
    from shapely.ops import unary_union
    L = Polygon()
    for r in w["lands"]:  # even-odd, as the page draws them: rings inside rings are holes
        L = L.symmetric_difference(Polygon(r).buffer(0))
    for name in ISLANDS:  # the wiki says these are islands: no land beyond touches them
        t = next(t for t in d["territories"] if t["name"] == name)
        shared = unary_union([Polygon(p).buffer(0) for p in t["polys"]]).boundary.intersection(L.buffer(1.5)).length
        if shared > 0:
            bad.append((f"join: {name} should be an island, but meets the land beyond along {shared:.0f} units", 0, 0, round(shared)))
    for a_, b_ in TOUCH:  # pairs the community map (or the wiki) has meeting, with no strip between
        ga, gb = (unary_union([Polygon(p).buffer(0) for t in d["territories"] if t["name"] == n for p in t["polys"]]) for n in (a_, b_))
        if ga.distance(gb) > 1:
            bad.append((f"border: {a_} and {b_} should meet, but are {ga.distance(gb):.0f} units apart", 0, 0, 0))
    # how long each of our territories' borders with the lands beyond is: one that grows (or appears) means outer land
    # has been drawn where the community map has our own land or sea, as west of Hordalant once was
    for t in d["territories"]:
        if t.get("sea"):
            continue
        n = unary_union([Polygon(p).buffer(0) for p in t["polys"]]).boundary.intersection(L.buffer(1.5)).length
        if n > SHARED.get(t["name"], 0) * 1.15 + 20:
            bad.append((f"border: {t['name']} meets the lands beyond along {n:.0f} units (was {SHARED.get(t['name'], 0)}); "
                        "compare with the community map (--compare), then update SHARED if it's right", 0, 0, 0))
    if len(argv) > 0:
        vis = np.full((H, W, 3), 245, np.uint8); vis[sea > 0] = (226, 207, 193); vis[lands > 0] = (215, 228, 236)
        vis[terr > 0] = (170, 170, 170); vis[cv2.dilate(thin | thinl, np.ones((5, 5), np.uint8)) > 0] = (0, 0, 255)
        cv2.imwrite(argv[0], cv2.resize(vis, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA))
    for what, x, y, L in sorted(bad, key=lambda b: -b[3]):
        print(f"  {what}" if what.startswith(("join", "border")) else f"  {'spike' if what == 'spike' else 'sliver of ' + what} {L} units long at ({x}, {y})")
    print(f"coast: {len(bad)} slivers (sea thinner than {DISC} units or land thinner than {LAND}, longer than {LONG})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
