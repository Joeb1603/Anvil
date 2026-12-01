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
from shapely.ops import unary_union

from .geometry import MAP_DIR, territory_polygons

LABELS = MAP_DIR / "coast_labels.json"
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
    # where the community map joins an outer land to ours across a narrow gap (Fjorknae to the land north of it),
    # keep the join: its land in a gap closed between the two stays land
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31))
    lands |= cv2.morphologyEx(lands | ours, cv2.MORPH_CLOSE, k) & wl & ~ours & box
    slivers = raw & ~lands  # thin strips along our coasts: our own land drawn in more detail, so they become sea
    seas = ((ws | slivers) & box & ~ours) & ~lands
    seas = cv2.morphologyEx(seas, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    # the Sea of Snow: sea within reach of its old outline, the part joined to that outline
    reach = cv2.dilate(sea_t, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (81, 81)))
    sos = box & ~lands & ~ourd & reach
    n_, lab_, st_, _ = cv2.connectedComponentsWithStats(sos)
    hit = {int(v) for v in np.unique(lab_[(sea_t > 0) & (sos > 0)]) if v}
    sos = np.isin(lab_, list(hit)).astype(np.uint8) * 255
    world["seaterr"] = {"Sea of Snow": polys_of(sos, (x0, y0), eps=6, min_area=2000)}
    world["box"] = [round(float(bx0 + x0), 1), round(float(by0 + y0), 1), round(float(bx1 + x0), 1), round(float(by1 + y0), 1)]
    world.setdefault("tseas", world.get("seas", []))
    # straight-edged like the Tactical outlines; inside the square everything that isn't land is sea, so the page
    # paints the square as sea and the lands on top (no gaps between separately simplified coasts)
    world["lands"] = polys_of(lands, (x0, y0), eps=6, min_area=600)
    world["seas"] = polys_of(seas, (x0, y0), eps=6)
    world.pop("farseas", None)
    # names: upright, each on its own land or sea (never on ours), moved to the nearest roomy spot of that kind
    # within about 45 miles if the map writes it elsewhere, else left out
    world["names"] = []
    room = {k: cv2.distanceTransform((m > 0).astype(np.uint8), cv2.DIST_L2, 5) for k, m in (("land", lands), ("sea", seas))}
    for n, v in lab["outer"].items():
        x, y = np.array([v["at"][0] * W / 100, v["at"][1] * H / 100, 1]) @ M.T
        cx, cy = int(round(x - x0)), int(round(y - y0))
        dt = room["sea" if v.get("sea") else "land"]
        r = 160 if v.get("sea") else 80
        ys_, xs_ = np.mgrid[max(0, cy - r):min(ch, cy + r), max(0, cx - r):min(cw, cx + r)]
        if not xs_.size:
            continue
        half = int(len(n) * 6.5) + 6  # half the name's width at the page's size, in our units
        ok = dt[ys_, xs_] >= 12
        for dx in (-half, -half // 2, half // 2, half):  # the whole name, not just its middle, on its own ground
            xx = np.clip(xs_ + dx, 0, cw - 1); ok &= dt[ys_, xx] >= 8
        if not ok.any():
            print(f"  left out {n}: no room for it near where the map writes it"); continue
        d2 = (xs_ - cx) ** 2 + (ys_ - cy) ** 2
        d2[~ok] = 10 ** 9
        i = np.unravel_index(np.argmin(d2), d2.shape)
        world["names"].append({"n": n, "x": round(float(xs_[i] + x0), 1), "y": round(float(ys_[i] + y0), 1),
                               "sea": bool(v.get("sea")), "u": v.get("u", "")})
    world["coast"] = {"fit_miles_median": round(float(np.median(err2)), 1), "sea_match": round(float(best), 3)}
    WORLD.write_text(json.dumps(world, separators=(",", ":")))
    print(f"coast: fit {np.median(err2):.1f} miles (median, worst {err2.max():.0f}); "
          f"{len(world['lands'])} land and {len(world['seas'])} sea outlines, {len(world['names'])} names")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
