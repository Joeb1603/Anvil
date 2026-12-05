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
          "Salt Flats of Sanath": 126, "Sarangrave": 94, "Shavronne": 120, "Tromsa": 0, "Tsirku": 0, "Veroigne": 267}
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
        from shapely.geometry import Polygon, Point, box as box_
    from shapely.ops import unary_union
    L = Polygon()
    for r in w["lands"]:  # even-odd, as the page draws them: rings inside rings are holes
        L = L.symmetric_difference(Polygon(r).buffer(0))
    for name in ISLANDS:  # the wiki says these are islands: no land beyond touches them
        t = next(t for t in d["territories"] if t["name"] == name)
        shared = unary_union([Polygon(p).buffer(0) for p in t["polys"]]).boundary.intersection(L.buffer(1.5)).length
        if shared > 0:
            bad.append((f"join: {name} should be an island, but meets the land beyond along {shared:.0f} units", 0, 0, round(shared)))
        near = unary_union([Polygon(p).buffer(0) for p in t["polys"]]).buffer(30).intersection(L).area  # and clearly so
        if near > 50:
            bad.append((f"join: {name} should be an island, but the land beyond comes within 30 units of it ({near:.0f} units²)", 0, 0, 0))
    # the fade: solid over the places we know, gone over the guesswork (Tsirku's northern edge, the land north of the
    # Jotun across the Sea of Snow)
    if isinstance(w.get("fade"), dict):
        import base64
        fb = w["fade"]["box"]; img = cv2.imdecode(np.frombuffer(base64.b64decode(w["fade"]["png"].split(",", 1)[1]), np.uint8), 0) / 255
        at = lambda x, y: img[min(img.shape[0] - 1, max(0, int((y - fb[1]) / (fb[3] - fb[1]) * img.shape[0]))), min(img.shape[1] - 1, max(0, int((x - fb[0]) / (fb[2] - fb[0]) * img.shape[1])))]
        for t in d["territories"]:
            if t["name"] not in ("Tsirku", "Fjorknae", "Sea of Snow") and at(*t["centre"]) < 0.9:
                bad.append((f"fade: {t['name']}, which we know, is faded ({at(*t['centre']):.2f})", 0, 0, 0))
        ts = next(t for t in d["territories"] if t["name"] == "Tsirku")
        top = [p for poly in ts["polys"] for p in poly if p[1] < min(q[1] for poly in ts["polys"] for q in poly) + 40]  # its whole northern edge
        fj = next(t for t in d["territories"] if t["name"] == "Fjorknae")["polys"][0]
        for x, y in fj:  # its near side shows, its far side can't be seen
            if x + y >= 660 and at(x, y) < 0.6:
                bad.append((f"fade: Fjorknae's near coast at ({x:.0f}, {y:.0f}) is hidden ({at(x, y):.2f})", 0, 0, 0))
            if x + y <= 450 and at(x, y) > 0.25:
                bad.append((f"fade: Fjorknae's far coast at ({x:.0f}, {y:.0f}) shows ({at(x, y):.2f}): it would settle whether it's an island", 0, 0, 0))
        for x, y in [(50, 420), (60, 470), (120, 320), (40, 360)]:  # the sea beyond its far side: unseen
            if at(x, y) > 0.25:
                bad.append((f"fade: the sea beyond Fjorknae at ({x}, {y}) shows ({at(x, y):.2f}): it would settle whether it's an island", 0, 0, 0))
        hl = json.loads((MAP / "fade_line.json").read_text())["line"] if (MAP / "fade_line.json").exists() else None
        if hl:  # nothing shows outside the hand-drawn edge
            hp = Polygon(hl)
            for x in range(int(fb[0]) + 10, int(fb[2]), 30):
                for y in range(int(fb[1]) + 10, int(fb[3]), 30):
                    if not hp.buffer(8).contains(Point(x, y)) and at(x, y) > 0.03:
                        bad.append((f"fade: ({x}, {y}) shows ({at(x, y):.2f}) outside the drawn edge", 0, 0, 0)); break
                else: continue
                break
        for y in range(int(fb[1]) + 10, int(fb[3]), 25):  # no hard edge at the square's east side
            if at(fb[2] - 10, y) > 0.03:
                bad.append((f"fade: the square's east edge shows at y {y} ({at(fb[2] - 10, y):.2f})", 0, 0, 0)); break
        if at(760, 269) < 0.6:  # the crack between Tsirku and Thule shows, up to the drawn edge
            bad.append((f"fade: the crack between Tsirku and Thule is faded ({at(760, 269):.2f}); it should follow the drawn edge", 0, 0, 0))
        for x in range(460, 700, 40):  # north of Tsirku: nothing
            if at(x, 200) > 0.02:
                bad.append((f"fade: north of Tsirku at ({x}, 200) shows ({at(x, 200):.2f})", 0, 0, 0)); break
        if L.intersection(box_(360, w["box"][1], 450, 395)).area > 1:
            bad.append(("fade: land drawn above the Sea of Snow's end beside Tsirku (its coast ripples poke through the fade)", 0, 0, 0))
        if L.intersection(box_(460, w["box"][1], 700, 230)).area > 1:  # (east of Tsirku the drawn edge decides)
            bad.append(("fade: land drawn north of Tsirku, where nothing is known", 0, 0, 0))
        sos = next(t for t in d["territories"] if t["name"] == "Sea of Snow")
        west = [p for poly in sos["polys"] for p in poly if p[0] < 140 and p[1] > 500]  # the Sea of Snow's far western shore (south of Fjorknae)
        for x, y in top + [(380, 385), (420, 385)] + west:  # Tsirku's north; the coast north of Tromsa; the west shore
            if at(x, y) > 0.25:  # barely there
                bad.append((f"fade: the unknown north at ({x:.0f}, {y:.0f}) still shows ({at(x, y):.2f})", 0, 0, 0)); break
    sos = next(t for t in d["territories"] if t["name"] == "Sea of Snow")  # its coast: no sharp spikes
    for r in sos["polys"]:
        for i in range(len(r)):
            a, b, c = np.array(r[i - 1], float), np.array(r[i], float), np.array(r[(i + 1) % len(r)], float)
            u, v = a - b, c - b
            if min(np.linalg.norm(u), np.linalg.norm(v)) > 3 and u @ v / (np.linalg.norm(u) * np.linalg.norm(v)) > np.cos(np.radians(30)):
                bad.append(("spike", round(b[0]), round(b[1]), round(min(np.linalg.norm(u), np.linalg.norm(v))))); break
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
        was = SHARED.get(t["name"], 0)
        if was and n < was * 0.8 - 20:  # a border that shrinks: sea where the land beyond should meet ours
            bad.append((f"border: {t['name']} meets the lands beyond along only {n:.0f} units (was {was}); sea may have opened up beside it", 0, 0, 0))
        if n > SHARED.get(t["name"], 0) * 1.15 + 20:
            bad.append((f"border: {t['name']} meets the lands beyond along {n:.0f} units (was {SHARED.get(t['name'], 0)}); "
                        "compare with the community map (--compare), then update SHARED if it's right", 0, 0, 0))
    if len(argv) > 0:
        vis = np.full((H, W, 3), 245, np.uint8); vis[sea > 0] = (226, 207, 193); vis[lands > 0] = (215, 228, 236)
        vis[terr > 0] = (170, 170, 170); vis[cv2.dilate(thin | thinl, np.ones((5, 5), np.uint8)) > 0] = (0, 0, 255)
        cv2.imwrite(argv[0], cv2.resize(vis, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA))
    for what, x, y, L in sorted(bad, key=lambda b: -b[3]):
        print(f"  {what}" if what.startswith(("join", "border", "fade")) else f"  {'spike' if what == 'spike' else 'sliver of ' + what} {L} units long at ({x}, {y})")
    print(f"coast: {len(bad)} slivers (sea thinner than {DISC} units or land thinner than {LAND}, longer than {LONG})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
