"""The lands and seas beyond the Empire, traced from a community-made map (used with its maker's permission).

    python3 -m mapbuilder.coast PATH/TO/MAP.jpg     # writes "lands", "farseas" and "names" into map/world.json

Only the coastlines are traced; the map itself is never stored or shown. Its sea is a pale cyan wash and its land
white paper, so land is "inside the frame and not sea". It is lined up with our map by a least-squares affine fit
of where it writes each territory's name (map/coast_labels.json, read by eye) to the centres of our outlines, then
nudged until its seas best match the wiki's Tactical Master Map seas (map/world.json "seas", from
mapbuilder.world). Run mapbuilder.world first. Near our coasts the Tactical seas win, since they line up exactly.
"""
from __future__ import annotations

import json
import sys

import cv2
import numpy as np
from shapely.geometry import Polygon
from shapely.geometry import box as sbox
from shapely.ops import unary_union

from .geometry import MAP_DIR, territory_polygons

LABELS = MAP_DIR / "coast_labels.json"
# the fade: measured out from the places we know (not these, whose outlines are guesses); solid within NEAR units,
# gone by FAR. In the north-west (north of the Jotun lands, west of Tsirku) almost nothing
# is known, so there it fades far sooner.
UNSURE = ["Tsirku", "Fjorknae", "Sea of Snow"]
FADE_LINE_AT = [(760, 269), (417, 362), (280, 946), (392, 1356)]  # follow the hand-drawn edge here (the owner's X's)
FADE_LINE_R, FADE_LINE_SOFT = 110, 30
NEAR, FAR = 20, 170
# places that fade sooner: (x from, x to, y from, y to) in our units, and how far out the map is gone there
FADE_ZONES = [((0, 500, 0, 440), 50),     # the north-west: the Sea of Snow's far shores, round Fjorknae
              ((500, 830, 0, 440), 110),  # Tsirku: its south shows, its whole northern edge fades
              ((0, 220, 0, 960), 50)]     # the Sea of Snow's west shore
ISLANDS = ["Fjorknae"]
SEEN_HALF = {"Fjorknae": 620}  # of these, only the side where x + y (our units) is above this was seen from the sea  # our territories the wiki says are islands: the lands beyond keep clear of them
WORLD = MAP_DIR / "world.json"
MILES = 900 / 1618  # miles per unit: the wiki's maps are "around 900 miles north to south"


def polys_of(mask, off, eps=2.0, min_area=300):
    cs, _ = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in cs:
        c = cv2.approxPolyDP(c, eps, True)
        if len(c) >= 3 and abs(cv2.contourArea(c)) > min_area:
            out.append([[round(float(x) + off[0], 1), round(float(y) + off[1], 1)] for x, y in c[:, 0]])
    return out


def main(argv) -> int:
    if not argv:
        raise SystemExit(__doc__)
    img = cv2.imread(argv[0])
    H, W = img.shape[:2]
    lab = json.loads(LABELS.read_text())
    data = json.loads((MAP_DIR / "data.json").read_text())
    terr = {t["name"]: t for t in data["territories"]}
    world = json.loads(WORLD.read_text())

    # 1. line up: where the map names each territory -> the centre of our outline
    src, dst = [], []
    for n, (gx, gy) in lab["territories"].items():
        if n in terr:
            c = unary_union([Polygon(p).buffer(0) for p in terr[n]["polys"] if len(p) > 2]).centroid
            src.append([gx * W / 100, gy * H / 100, 1]); dst.append([c.x, c.y])
    src, dst = np.array(src), np.array(dst)
    A = np.linalg.lstsq(src, dst, rcond=None)[0].T
    err = np.linalg.norm(src @ A.T - dst, axis=1) * MILES

    # 2. land and sea on the community map
    b, g, r = (img[..., i].astype(int) for i in range(3))
    sea = (((b - r) > 6) & ((g - r) > 6)).astype(np.uint8) * 255
    sea = cv2.morphologyEx(sea, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    sea = cv2.morphologyEx(sea, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n_, lab_, st_, _ = cv2.connectedComponentsWithStats(sea)  # the teal lettering and border dashes are small
    keep = np.zeros_like(sea)
    for i in range(1, n_):
        if st_[i, cv2.CC_STAT_AREA] > 8000:
            keep[lab_ == i] = 255
    sea = keep
    fr = lab["frame"]
    frame = np.zeros((H, W), np.uint8)
    cv2.rectangle(frame, (int(fr[0] * W / 100), int(fr[1] * H / 100)), (int(fr[2] * W / 100), int(fr[3] * H / 100)), 255, -1)
    sea &= frame
    land = frame & ~sea
    land = cv2.morphologyEx(land, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))

    # 3. onto a canvas in our units covering the community map's frame
    corners = np.array([[0, 0, 1], [W, 0, 1], [0, H, 1], [W, H, 1]]) @ A.T
    x0, y0 = np.floor(corners.min(0)).astype(int); x1, y1 = np.ceil(corners.max(0)).astype(int)
    cw, ch = x1 - x0, y1 - y0
    tac = np.zeros((ch, cw), np.uint8)
    for p in world.get("tseas") or world["seas"]:  # the Tactical map's seas, even-odd (outlines and their holes)
        one = np.zeros_like(tac); cv2.fillPoly(one, [np.round(np.array(p) - [x0, y0]).astype(np.int32)], 255); tac ^= one
    ours = np.zeros((ch, cw), np.uint8)
    for t in data["territories"]:
        for p in t["polys"]:
            cv2.fillPoly(ours, [np.round(np.array(p) - [x0, y0]).astype(np.int32)], 255)
    tframe = np.zeros_like(ours)  # where the Tactical map says something (its seas or our land)
    tframe[(tac > 0) | (ours > 0)] = 1
    tframe = cv2.dilate(tframe, np.ones((41, 41), np.uint8))

    def warp(M, m):
        M2 = M.copy(); M2[:, 2] -= [x0, y0]
        return cv2.warpAffine(m, M2, (cw, ch), flags=cv2.INTER_NEAREST)

    def iou(M):
        w = warp(M, sea) > 0
        k = tframe > 0
        return ((w & (tac > 0) & k).sum()) / max(1, ((w | (tac > 0)) & k).sum())

    # 4. nudge: shift, scale and a little rotation, to best match the Tactical seas
    p = np.zeros(5); best = iou(A); steps = [8.0, 8.0, 0.01, 0.01, 0.5]
    def make(q):
        tx, ty, sx, sy, rot = q
        c, s = np.cos(np.radians(rot)), np.sin(np.radians(rot))
        R = np.array([[c * (1 + sx), -s], [s, c * (1 + sy)]])
        M = A.copy(); M[:, :2] = R @ A[:, :2]
        ctr = np.array([W / 2, H / 2, 1]) @ A.T
        M[:, 2] = R @ (A[:, 2] - ctr) + ctr + [tx, ty]
        return M
    start = best
    for _ in range(0):  # the Tactical seas are blocky, so matching them pulls the fit off the names: kept off
        for k in range(5):
            for sgn in (1, -1):
                while True:
                    q = p.copy(); q[k] += sgn * steps[k]; v = iou(make(q))
                    if v > best + 1e-4: p, best = q, v
                    else: break
        steps = [s / 2 for s in steps]
    M = make(p)
    err2 = np.linalg.norm(src @ M.T - dst, axis=1) * MILES

    # 5. land and sea beyond our outlines. The community map's coasts are far more detailed than the Tactical
    #    map's blocky seas, so it supplies both; the Tactical seas are kept in "tseas" as the fallback.
    #    Where the community map draws our coasts further out than the Tactical outlines, the difference is a thin
    #    strip of land we already show: it becomes sea, so the sea meets our borders. Only real landmasses stay.
    wl, wf, ws = warp(M, land), warp(M, frame), warp(M, sea)
    # the community map's square, as an upright rectangle in our units: nothing is drawn outside it
    ys_, xs_ = np.nonzero(wf); box = np.zeros_like(wf)
    bx0, bx1, by0, by1 = xs_.min(), xs_.max() + 1, ys_.min(), ys_.max() + 1
    box[int(by0):int(by1), int(bx0):int(bx1)] = 255
    # the Sea of Snow, reshaped: the community map's sea within reach of the Tactical outline (the wiki's wedge),
    # so land closes it to the north and west as on that map. Our land masks below leave it out, so the
    # community land there is drawn.
    RESHAPE = ["Sea of Snow"]
    orig = territory_polygons()
    sea_t = np.zeros_like(ours)
    for n in RESHAPE:
        for p in orig[n]["polys"]:
            cv2.fillPoly(sea_t, [np.round(np.array(p) - [x0, y0]).astype(np.int32)], 255)
    land_t = np.zeros_like(ours)  # our territories other than the reshaped seas
    for t in data["territories"]:
        if t["name"] not in RESHAPE:
            for p in t["polys"]:
                cv2.fillPoly(land_t, [np.round(np.array(p) - [x0, y0]).astype(np.int32)], 255)
    ours = land_t
    ourd = cv2.dilate(ours, np.ones((7, 7), np.uint8))
    raw = wl & ~ourd & box
    lands = cv2.morphologyEx(raw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
    n_, lab_, st_, _ = cv2.connectedComponentsWithStats(lands)
    lands = np.zeros_like(lands)
    for i in range(1, n_):
        if st_[i, cv2.CC_STAT_AREA] > 2000:
            lands[lab_ == i] = 255
    # where the community map joins an outer land to ours across a narrow gap (beside Tsirku), keep the join: its
    # land in a gap closed between the two stays land. Islands are left out, and keep clear water round them.
    isl_r = np.zeros_like(ours)
    for t in data["territories"]:
        if t["name"] in ISLANDS:
            for p in t["polys"]:
                cv2.fillPoly(isl_r, [np.round(np.array(p) - [x0, y0]).astype(np.int32)], 255)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31))
    lands |= cv2.morphologyEx(lands | (ours & ~isl_r), cv2.MORPH_CLOSE, k) & wl & ~ours & box & ~cv2.dilate(isl_r, np.ones((81, 81), np.uint8))
    slivers = raw & ~lands  # thin strips along our coasts: our own land drawn in more detail, so they become sea
    seas = ((ws | slivers) & box & ~ours) & ~lands
    seas = cv2.morphologyEx(seas, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    # the Sea of Snow: sea within reach of its old outline, the part joined to that outline
    # its sea from the wedge across to our coast, but no further south than the wedge goes
    reach = cv2.dilate(sea_t, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (241, 241)))
    reach[np.nonzero(sea_t.any(axis=1))[0].max() + 10:] = 0
    sos = box & ~lands & ~land_t & reach
    n_, lab_, st_, _ = cv2.connectedComponentsWithStats(sos)
    hit = {int(v) for v in np.unique(lab_[(sea_t > 0) & (sos > 0)]) if v}
    sos = np.isin(lab_, list(hit)).astype(np.uint8) * 255
    allt = land_t | sos  # everything of ours, drawn over the lands beyond
    for t in data["territories"]:
        if t.get("sea") and t["name"] not in RESHAPE:
            for p in t["polys"]:
                cv2.fillPoly(allt, [np.round(np.array(p) - [x0, y0]).astype(np.int32)], 255)
    disc = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    edge = box & ~cv2.erode(box, disc(12))
    # on the grid: the lands run under our outlines and out to the square's edge (never into open sea); sea too thin
    # to be real (a channel between land and ours, the needle tip of an inlet) becomes land; land too thin to be real
    # becomes sea; and the lands beyond all reach the square's edge, so pieces inside it are strays
    m = lands | (cv2.dilate(lands, disc(14)) & (allt | edge) & box)
    free = box & ~m & ~land_t  # the sea territories are open sea: a gap beside them is part of it
    thin = free & ~cv2.morphologyEx(free, cv2.MORPH_OPEN, disc(9))
    n_, lab_, _, _ = cv2.connectedComponentsWithStats(thin)
    m = m | (np.isin(lab_, [int(v) for v in np.unique(lab_[(cv2.dilate(m, disc(3)) > 0) & (thin > 0)]) if v]).astype(np.uint8) * 255)
    vis = m & ~allt
    m = m & ~(vis & ~cv2.morphologyEx(vis, cv2.MORPH_OPEN, disc(5)))
    n_, lab_, _, _ = cv2.connectedComponentsWithStats(m)
    rim = np.unique(np.concatenate([lab_[0], lab_[-1], lab_[:, 0], lab_[:, -1], lab_[edge > 0]]))
    lands = np.isin(lab_, [int(v) for v in rim if v]).astype(np.uint8) * 255
    for n, poly in (lab.get("sea") or {}).items():  # corrections read from the community map (map/coast_labels.json)
        if not n.startswith("_"):
            cv2.fillPoly(lands, [np.round(np.array(poly) - [x0, y0]).astype(np.int32)], 0)
    world["box"] = [round(float(bx0 + x0), 1), round(float(by0 + y0), 1), round(float(bx1 - 1 + x0), 1), round(float(by1 - 1 + y0), 1)]  # outlines run through pixel centres
    world.setdefault("tseas", world.get("seas", []))
    # as shapes: straight-edged like the Tactical outlines, then our outlines cut out of them exactly, so every shared
    # border is the same line and nothing (no hairline of sea or land) can open up between separately simplified
    # outlines. The page paints the square as sea, then the lands, the waves and our territories.
    def shape(mask, eps):
        g = Polygon()
        for p in polys_of(mask, (x0, y0), eps=eps, min_area=600):
            g = g.symmetric_difference(Polygon(p).buffer(0))  # even-odd: outlines and their holes
        return g
    def despike(r):  # a corner that turns straight back is a spike of no width: it draws as a stray tick
        changed = True
        while changed and len(r) > 3:
            changed = False
            for i in range(len(r)):
                a, b, c = np.array(r[i - 1]), np.array(r[i]), np.array(r[(i + 1) % len(r)])
                u, v = a - b, c - b
                if np.linalg.norm(u) and np.linalg.norm(v) and u @ v / (np.linalg.norm(u) * np.linalg.norm(v)) > 0.985:
                    del r[i]; changed = True; break
        return r
    def rings(g, min_area=0):
        out = []
        for q in getattr(g, "geoms", [g]):
            if q.geom_type != "Polygon" or q.area <= min_area:
                continue
            for r in [q.exterior, *q.interiors]:
                out.append(despike([[round(x, 1), round(y, 1)] for x, y in list(r.coords)[:-1]]))
        return out
    B = sbox(*world["box"])
    TL = unary_union([Polygon(p).buffer(0) for t in data["territories"] if not t.get("sea") for p in t["polys"] if len(p) > 2])
    TS = unary_union([Polygon(p).buffer(0) for t in data["territories"] if t.get("sea") and t["name"] not in RESHAPE
                      for p in t["polys"] if len(p) > 2])
    L0 = shape(lands, 6).intersection(B).difference(TL).difference(TS)
    smooth = lambda g, r=10: g.buffer(r, join_style=1).buffer(-2 * r, join_style=1).buffer(r, join_style=1).simplify(2)  # no spikes or notches
    S = smooth(shape(sos, 6))  # the Sea of Snow, closed up to our coast across the gap simplifying leaves, never over land
    S = unary_union([S, S.buffer(9, join_style=2).intersection(TL.buffer(9, join_style=2))]).intersection(B).difference(TL).difference(TS).difference(L0)
    S = unary_union([q for q in getattr(S, "geoms", [S]) if q.area > 2000])
    world["seaterr"] = {"Sea of Snow": rings(S)}
    L = shape(lands, 6).intersection(B).difference(TL).difference(TS).difference(S)
    # islands (the wiki: Fjorknae lies across the Blood Straits, "what looks to be a huge island"): sea all round
    ISL = unary_union([Polygon(p).buffer(0) for t in data["territories"] if t["name"] in ISLANDS for p in t["polys"] if len(p) > 2])
    L = L.difference(ISL.buffer(40))  # about 22 miles of open water all round
    TZ0 = unary_union([Polygon(p).buffer(0) for t in data["territories"] if t["name"] == "Tsirku" for p in t["polys"] if len(p) > 2])
    # north of Tsirku and of the Sea of Snow's end beside it: nothing is known, so no land, coast or ripple is drawn
    # there (the crack between Tsirku and Thule follows the hand-drawn edge instead)
    top = world["box"][1]
    NORTH = Polygon([(360, top), (712, top), (712, 300), (655, 254), (560, 248), (470, 290), (445, 360), (440, 372), (360, 372)]).difference(TL.buffer(1)).difference(TS.buffer(1))
    L = L.difference(NORTH)
    rim_ = B.difference(B.buffer(-10, join_style=2))  # straightening pulls the lands in from the square's edge: back out to it
    L = unary_union([L, rim_.intersection(L.buffer(10, join_style=2))]).intersection(B).difference(TL).difference(TS).difference(S)
    # the Sea of Snow runs up to Tsirku (whose outline is our estimate; the wiki believes they border): lands beyond
    # in the gap between them are its sea
    TZ = unary_union([Polygon(p).buffer(0) for t in data["territories"] if t["name"] == "Tsirku" for p in t["polys"] if len(p) > 2])
    gap = L.intersection(S.buffer(25, join_style=2)).intersection(TZ.buffer(25, join_style=2)).difference(TZ).difference(S)
    S = smooth(unary_union([S, gap]).buffer(0)).difference(TL).difference(TS); L = L.difference(gap).difference(S)
    L = L.buffer(-2, join_style=2).buffer(2, join_style=2).intersection(B).difference(TL).difference(TS).difference(S)  # no hairlines
    # needles of sea left where three outlines meet (narrower than about 4 miles): land
    for _ in range(2):
        G = B.difference(L).difference(TL).difference(TS)
        needles = G.difference(G.buffer(-4.5, join_style=2).buffer(4.5, join_style=2))
        needles = unary_union([q for q in getattr(needles, "geoms", [needles]) if q.geom_type == "Polygon" and q.intersects(L.buffer(0.5)) and q.area < 400])
        L = unary_union([L, needles]).buffer(0)
        S = S.difference(L)
    S = S.buffer(-1, join_style=2).buffer(1, join_style=2).difference(L)  # no zero-width spikes where pieces joined
    world["seaterr"] = {"Sea of Snow": rings(unary_union([q for q in getattr(S, "geoms", [S]) if q.area > 2000]))}
    L = L.buffer(-0.5, join_style=2).buffer(0.5, join_style=2).simplify(0.3)  # no zero-width spikes (they draw as ticks)
    L = L.difference(NORTH).difference(sbox(360, world["box"][1], 450, 395))  # and no sliver above the Sea of Snow's end
    world["lands"] = rings(L, 300)
    # the sea painted under everything, minus our own land: faded land then fades to the page, not to blue
    world["seabg"] = rings(B.difference(TL.buffer(0.5)), 50)
    world["seas"] = rings(B.difference(L).difference(TL).difference(TS).difference(S), 50)  # where the waves go
    # the grid again, from the shapes, for placing names
    def grid(g):
        mk = np.zeros_like(lands)
        for r in rings(g):
            one = np.zeros_like(lands); cv2.fillPoly(one, [np.round(np.array(r) - [x0, y0]).astype(np.int32)], 255); mk ^= one
        return mk
    lands, seas = grid(L), grid(B.difference(L).difference(TL).difference(TS).difference(S))
    allt = allt | grid(S)
    world.pop("farseas", None)
    # names: upright, each on its own land or sea (never on ours), moved to the nearest roomy spot of that kind
    # within about 45 miles if the map writes it elsewhere, else left out
    # the fade, as a small greyscale picture the page uses as a mask (from our own outlines, not the community map)
    unknown_n = np.zeros_like(land_t)
    for r_ in rings(NORTH):
        one = np.zeros_like(unknown_n); cv2.fillPoly(one, [np.round(np.array(r_) - [x0, y0]).astype(np.int32)], 255); unknown_n ^= one
    known = np.zeros_like(land_t)
    for t in data["territories"]:
        if t["name"] not in UNSURE:
            for p in t["polys"]:
                cv2.fillPoly(known, [np.round(np.array(p) - [x0, y0]).astype(np.int32)], 255)
    # what the captains saw of Fjorknae: its side facing the Blood Straits and the Sea of Snow (south and east); its far
    # side stays unseen, so whether it is an island can't be told
    seen = np.zeros_like(known)
    for t in data["territories"]:
        if t["name"] in SEEN_HALF:
            for p in t["polys"]:
                cv2.fillPoly(seen, [np.round(np.array(p) - [x0, y0]).astype(np.int32)], 255)
    yy_, xx_ = np.mgrid[0:known.shape[0], 0:known.shape[1]]
    seen[(xx_ + x0) + (yy_ + y0) < SEEN_HALF["Fjorknae"]] = 0
    known |= seen
    dk = cv2.distanceTransform((known == 0).astype(np.uint8), cv2.DIST_L2, 5)
    far = np.full(known.shape, float(FAR), np.float32)
    for (ax, bx, ay, by), f in FADE_ZONES:
        sl = (slice(max(0, ay - y0), max(0, by - y0)), slice(max(0, ax - x0), max(0, bx - x0)))
        far[sl] = np.minimum(far[sl], f)
    far = cv2.GaussianBlur(far, (0, 0), 40)  # zones blend into each other, no hard lines
    near = np.minimum(NEAR, far * 0.12)
    tt = np.clip((dk - near) / (far - near), 0, 1)
    alpha = cv2.GaussianBlur(1 - tt * tt * (3 - 2 * tt), (0, 0), 4)  # smoothstep, softened
    # north of Tsirku nothing at all is known: nothing shows there, land or sea
    # where the distance-based fade cut in too far or poked out (FADE_LINE_AT), follow the edge drawn by hand
    # (map/fade_line.json): solid inside it, fading over the last FADE_LINE_SOFT units to nothing at the line
    fl = MAP_DIR / "fade_line.json"
    if fl.exists():
        hand = np.zeros_like(known); cv2.fillPoly(hand, [np.round(np.array(json.loads(fl.read_text())["line"]) - [x0, y0]).astype(np.int32)], 255)
        hd = np.clip(cv2.distanceTransform((hand > 0).astype(np.uint8), cv2.DIST_L2, 5) / FADE_LINE_SOFT, 0, 1)
        hand_a = hd * hd * (3 - 2 * hd)
        wt = np.zeros(known.shape, np.float32)
        for (px, py) in FADE_LINE_AT:
            cv2.circle(wt, (int(px - x0), int(py - y0)), FADE_LINE_R, 1.0, -1)
        wt = cv2.GaussianBlur(wt, (0, 0), FADE_LINE_R / 3)
        alpha = hand_a  # the drawn edge sets the fade all the way round (the distance-based fade above is kept as a fallback when no line exists)
        alpha = np.minimum(alpha, hand_a)  # and nothing at all shows outside the drawn edge
    alpha *= 1 - cv2.GaussianBlur(unknown_n.astype(np.float32) / 255, (0, 0), 6)  # last, so nothing brings it back
    ex = np.clip(np.minimum.reduce([xx_ + x0 - world["box"][0], world["box"][2] - (xx_ + x0), yy_ + y0 - world["box"][1], world["box"][3] - (yy_ + y0)]) / 70 - 0.2, 0, 1)
    alpha *= ex * ex * (3 - 2 * ex)  # gone before the square's edges, so no straight cut
    fade_full = alpha
    crop = alpha[int(by0):int(by1), int(bx0):int(bx1)]
    small = cv2.resize(crop, (crop.shape[1] // 2, crop.shape[0] // 2), interpolation=cv2.INTER_AREA)
    import base64
    ok_, png = cv2.imencode(".png", np.round(small * 255).astype(np.uint8))
    world["fade"] = {"png": "data:image/png;base64," + base64.b64encode(png.tobytes()).decode(), "box": world["box"]}
    world["names"] = []

    room = {k: cv2.distanceTransform((m > 0).astype(np.uint8), cv2.DIST_L2, 5) for k, m in (("land", lands & ~allt), ("sea", seas & ~allt))}
    for n, v in lab["outer"].items():
        x, y = np.array([v["at"][0] * W / 100, v["at"][1] * H / 100, 1]) @ M.T
        cx, cy = int(round(x - x0)), int(round(y - y0))
        dt = room["sea" if v.get("sea") else "land"]
        r = 300 if v.get("sea") else 80
        ys_, xs_ = np.mgrid[max(0, cy - r):min(ch, cy + r), max(0, cx - r):min(cw, cx + r)]
        if not xs_.size:
            continue
        half = int(len(n) * 6.5) + 6  # half the name's width at the page's size, in our units
        near = fade_full[ys_, xs_] >= 0.5  # no name out where the map has mostly faded away
        ok = (dt[ys_, xs_] >= 12) & near
        for dx in (-half, -half // 2, half // 2, half):  # the whole name, not just its middle, on its own ground
            xx = np.clip(xs_ + dx, 0, cw - 1); ok &= dt[ys_, xx] >= 8
        rot = 0
        if not ok.any() and v.get("sea"):  # no room across: a sea name may run up its strip of sea along the edge
            ok = (dt[ys_, xs_] >= 12) & near
            for dy in (-half, -half // 2, half // 2, half):
                yy = np.clip(ys_ + dy, 0, ch - 1); ok &= dt[yy, xs_] >= 8
            rot = -90
        if not ok.any():
            print(f"  left out {n}: no room for it near where the map writes it"); continue
        d2 = (xs_ - cx) ** 2 + (ys_ - cy) ** 2
        d2[~ok] = 10 ** 9
        i = np.unravel_index(np.argmin(d2), d2.shape)
        px, py = int(xs_[i]), int(ys_[i])  # keep later names clear of this one (and its holder line beneath)
        hw, hh = (half + 14, 34) if rot == 0 else (34, half + 14)
        for k_ in ("land", "sea"):
            room[k_][max(0, py - hh):py + hh + (16 if v.get("h") else 0), max(0, px - hw):px + hw] = 0
        world["names"].append({"n": n, "x": round(float(xs_[i] + x0), 1), "y": round(float(ys_[i] + y0), 1),
                               "sea": bool(v.get("sea")), "u": v.get("u", ""), "h": v.get("h", ""), "rot": rot})
    # rough borders between the named lands beyond: halfway between each pair of names (a Voronoi diagram), only over
    # their land and clear of ours. A guess, drawn dashed and fading out away from the Empire.
    from shapely.geometry import MultiPoint
    from shapely.ops import voronoi_diagram
    pts = [(n["x"], n["y"]) for n in world["names"] if not n["sea"]]
    world["borders"] = []
    if len(pts) > 1:
        bx = world["box"]
        V = list(voronoi_diagram(MultiPoint(pts), envelope=sbox(bx[0] - 500, bx[1] - 500, bx[2] + 500, bx[3] + 500)).geoms)
        LL = Polygon()
        for r in world["lands"]:
            LL = LL.symmetric_difference(Polygon(r).buffer(0))
        inner, clear = LL.buffer(-3), TL.buffer(4)
        for i in range(len(V)):
            for j in range(i + 1, len(V)):
                e = V[i].intersection(V[j])
                if e.length:
                    seg = e.intersection(inner).difference(clear)
                    for g in getattr(seg, "geoms", [seg]):
                        if g.geom_type == "LineString" and g.length > 15:
                            world["borders"].append([[round(x, 1), round(y, 1)] for x, y in g.coords])
    world["coast"] = {"fit_miles_median": round(float(np.median(err2)), 1), "sea_match": round(float(best), 3)}
    WORLD.write_text(json.dumps(world, separators=(",", ":")))
    print(f"coast: fit {np.median(err2):.1f} miles (median, worst {err2.max():.0f}); "
          f"{len(world['lands'])} land and {len(world['seas'])} sea outlines, {len(world['names'])} names")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
