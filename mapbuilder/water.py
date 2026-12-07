"""Rivers and lakes, traced from the wiki's illustrated master map.

    python3 -m mapbuilder.water PATH/TO/Map-illustrated-superdetailed-full.png   # writes map/water.json

Only lines and outlines are traced; the map itself is never stored or shown. The illustrated map is lined up with
ours through the region names it writes (map/water_control.json: where each name sits on it, in per cent, and the
centre of that region on our map), with a smoothed thin-plate spline.

Rivers are read as a few waypoints each (RIVERS) and traced between them along the map's blue lines; lakes are
found by the density of their hatching inside a box drawn round each (LAKES). Then every river is made continuous:
a tributary ends exactly on a point of the river it joins, and a river that reaches the sea or a lake ends just
inside it (running on, or bending onto the shore, where the two maps' coasts differ). problems() lists anything
that would look wrong (a gap, a hook, a river crossing the sea); the build fails on any of them.
"""
from __future__ import annotations

import json
import math
import sys

from .geometry import MAP_DIR

WATER = MAP_DIR / "water.json"
CONTROL = MAP_DIR / "water_control.json"
CONTROL_SKIP = ["Skymark", "West Marsh", "Goldglades", "Torres", "Lightsea", "Calvos Sound"]  # atlas seeds off-centre

# name: waypoints (illustrated map, per cent, in the direction of flow), where it ends, and options:
#   to: "sea" | "lake:NAME" | "river:NAME"; start: "lake:NAME" | "sea" (rivers that leave a lake or sea)
#   minor: drawn thinner; unnamed: no label; names: [(label, fraction along)] for a river with several names
#   mouth_in / mouth_near: reach the sea along this territory's shore, near this atlas point
#   avoid: territories to keep clear of (where the two maps' borders disagree)
#   bend: the sharpest bend allowed (degrees over 8 units), for a real meander the check would otherwise flag
RIVERS = {
    "Gancio": dict(pts=[(59.6, 48.0), (59.6, 51.0), (58.05, 53.3), (56.03, 54.8), (54.94, 56.75), (53.97, 58.2),
                        (52.7, 61.0), (51.0, 65.2), (50.5, 69.5), (50.1, 71.4)], to="sea",
                   names=[("River of Sighs", 0.2), ("Gancio", 0.62)], mouth_in="Sarvos", mouth_near=(895, 966),
                   avoid=["Karov", "Casinea"]),
    "Fortress of Salt stream": dict(pts=[(54.86, 47.6), (55.78, 48.9), (56.54, 51.35), (56.03, 52.35), (56.24, 53.3),
                                         (56.03, 54.8)], to="river:Gancio", minor=True, unnamed=True),
    "Vassa": dict(pts=[(44.67, 66.87), (44.58, 68.95), (44.85, 71.15), (45.77, 73.35)], to="sea",
                  mouth_in="Sarvos", mouth_near=(866, 966), avoid=["Madruga"]),
    "Singing Caves stream": dict(pts=[(42.7, 65.9), (43.39, 67.0), (44.49, 67.6)], to="river:Vassa", minor=True,
                                 unnamed=True),
    "Torres stream": dict(pts=[(41.7, 73.7), (43.2, 73.55), (44.6, 73.5)], to="river:Vassa", minor=True, unnamed=True),
    "Haros": dict(pts=[(70.66, 66.9), (68.86, 67.55), (67.66, 69.55), (67.26, 71.55), (67.56, 74.21), (67.26, 76.35),
                       (66.96, 77.41)], to="river:Couros", avoid=["Morrow"]),
    "Couros": dict(pts=[(71.06, 76.35), (68.66, 77.15), (66.96, 77.55), (65.26, 78.75), (63.66, 80.08), (62.16, 80.75),
                        (60.3, 81.0)], to="sea"),
    "Utique": dict(pts=[(70.66, 81.4), (70.1, 79.4), (69.56, 77.4)], to="river:Couros", minor=True),
    "Meade": dict(pts=[(41.97, 53.36), (41.65, 54.9), (42.0, 55.6), (41.65, 56.2), (40.83, 56.2), (39.18, 56.1),
                       (37.17, 57.2), (35.52, 57.1), (34.06, 56.66)], to="lake:Westmere"),
    "Ash": dict(pts=[(44.44, 57.24), (43.4, 56.85), (42.47, 56.5), (41.65, 56.2)], to="river:Meade", minor=True),
    "Mournwold stream": dict(pts=[(37.44, 66.4), (38.8, 64.4), (39.73, 62.6), (39.9, 60.9), (39.55, 59.4),
                                  (38.63, 58.4), (37.17, 57.6)], to="river:Meade", minor=True, unnamed=True),
    "Scorrero": dict(pts=[(23.1, 74.85), (23.9, 76.3), (26.65, 77.9), (28.4, 79.2), (29.85, 80.7), (32.5, 82.3),
                          (35.2, 85.1), (37.3, 86.8), (39.46, 88.0)], to="sea"),
    "Damata stream": dict(pts=[(29.05, 74.3), (30.74, 75.1), (29.85, 78.5), (29.94, 80.6)], to="river:Scorrero",
                          minor=True, unnamed=True),
    "Burnish stream": dict(pts=[(20.35, 80.06), (24.87, 80.96), (28.96, 81.8), (31.27, 81.56)], to="river:Scorrero",
                           minor=True, unnamed=True),
    "Yellow Chase stream": dict(pts=[(21.8, 82.75), (23.27, 82.03), (25.05, 80.96)], to="river:Burnish stream",
                                minor=True, unnamed=True),
    "Lucksprings stream": dict(pts=[(30.65, 89.7), (32.16, 89.6), (32.07, 88.1), (33.1, 86.9), (35.2, 86.7)],
                               to="river:Scorrero", minor=True, unnamed=True),
    "Lightsea stream": dict(pts=[(42.04, 83.27), (42.84, 84.05), (44.1, 84.9)], to="sea", minor=True, unnamed=True),
    "Volg": dict(pts=[(16.76, 61.85), (16.88, 59.9), (17.49, 58.25), (17.37, 55.96), (17.98, 54.57), (20.06, 52.78),
                      (20.18, 51.55)], to="sea"),
    "Hellis": dict(pts=[(14.25, 56.13), (15.17, 55.96), (16.15, 54.65), (17.98, 54.57)], to="river:Volg", minor=True),
    "Hjatter": dict(pts=[(14.62, 51.03), (16.15, 51.26), (17.13, 50.74), (17.98, 49.75)], to="sea", minor=True),
    "Broken Barrow river": dict(pts=[(74.6, 33.9), (75.6, 36.1), (74.9, 38.0), (74.9, 39.4), (75.0, 40.3)], to="sea",
                                minor=True, unnamed=True),
    "Livardz river": dict(pts=[(69.95, 35.5), (69.6, 36.4), (68.85, 37.5), (69.1, 38.15), (70.0, 38.6), (70.75, 39.2)], to="sea", minor=True, unnamed=True,
                          bend=80),   # a real meander below Triosk
    "Ulvenwater": dict(pts=[(64.3, 49.6), (66.0, 49.9), (67.7, 49.8), (68.8, 49.0), (70.5, 47.7)], to="sea"),
    "Nameless River": dict(pts=[(76.0, 46.2), (77.5, 47.3), (78.6, 49.7), (79.4, 51.5)], start="sea",
                           to="lake:Barren Sea"),
    "Nameless River east": dict(pts=[(85.3, 53.4), (87.0, 52.6), (89.0, 52.4), (91.5, 52.8), (93.5, 53.9),
                                     (95.4, 55.0)], start="lake:Barren Sea", to="sea", unnamed=True),
    "Feverwater outflow": dict(pts=[(86.4, 73.8), (87.4, 71.5), (88.6, 69.2), (89.9, 66.0), (91.5, 63.5), (93.3, 60.5),
                                    (94.6, 57.5), (95.4, 55.3)], start="lake:Feverwater",
                                   to="river:Nameless River east", unnamed=True),
    "Dourfell stream": dict(pts=[(79.9, 57.5), (79.5, 60.5), (79.0, 62.3)], start="lake:Barren Sea",
                            to="lake:Dourfell lake", minor=True, unnamed=True),
    "Peregro stream": dict(pts=[(75.9, 73.2), (77.0, 73.0), (78.5, 72.5), (79.0, 72.0)], to="lake:Feverwater",
                           minor=True, unnamed=True),
}

# name: seeds (per cent), box (x0, x1, y0, y1 per cent) the lake lies inside, options for find_lake; unnamed lakes
# get no label. A lake's hatching is found by density (R: window radius px, T: share of blue), opened by O px (to
# cut off rivers), closed by C px (to swallow labels written on it); fill paints water under a label.
LAKES = {
    "Westmere": dict(seeds=[(31.5, 54.5)], box=(29.2, 34.6, 51.0, 57.9), R=22, T=0.05, O=24),
    "Sarda": dict(seeds=[(28.85, 29.6)], box=(26.8, 30.5, 27.5, 31.2), T=0.055),
    "Atkonaroq": dict(seeds=[(31.54, 35.3)], box=(29.2, 34.5, 30.1, 38.3)),
    "Lansipari": dict(seeds=[(24.33, 37.25)], box=(21.7, 25.7, 34.4, 41.4)),
    "Ittanpari": dict(seeds=[(26.9, 36.6), (27.6, 35.5)], box=(25.5, 28.6, 32.9, 39.9), T=0.055),
    "Rikkivesi": dict(seeds=[(33.37, 41.8)], box=(27.3, 35.9, 38.4, 45.1)),
    "East Floes north lake": dict(seeds=[(37.04, 33.17)], box=(34.6, 40.9, 31.2, 35.3), unnamed=True),
    "East Floes south lake": dict(seeds=[(40.7, 36.1)], box=(37.1, 42.0, 34.8, 37.9), unnamed=True),
    "Bruckland lakes": dict(seeds=[(36.67, 41.18), (38.26, 41.18)], box=(35.6, 39.2, 39.5, 42.4), unnamed=True),
    "Kronevann": dict(seeds=[(37.29, 44.28)], box=(35.4, 39.8, 42.6, 46.0), T=0.05, O=14),
    "Skymark lake": dict(seeds=[(33.99, 46.08)], box=(32.7, 35.0, 44.7, 47.3), unnamed=True),
    "Sovevann": dict(seeds=[(31.54, 48.7), (33.13, 49.18)], box=(28.0, 34.6, 45.4, 52.6), O=20),
    "Lake Dauthötter": dict(seeds=[(52.0, 24.5)], box=(49.0, 56.5, 20.7, 27.3), O=20, C=26,
                            fill=[(52.9, 23.4, 60), (53.7, 22.9, 45)]),
    "Erskjuvaten lake": dict(seeds=[(61.5, 26.5)], box=(58.3, 64.5, 23.0, 27.8), O=20, unnamed=True),
    "Coldmere": dict(seeds=[(61.3, 29.3)], box=(59.0, 62.4, 27.8, 30.8), O=14),
    "Barren Sea": dict(seeds=[(82.5, 55.0)], box=(77.0, 87.0, 50.5, 58.5)),
    "Dourfell lake": dict(seeds=[(78.2, 63.8)], box=(75.5, 80.5, 60.5, 66.5), unnamed=True),
    "Feverwater": dict(seeds=[(82.0, 74.5)], box=(78.0, 87.0, 71.0, 77.5)),
}
LAKE_DEFAULTS = dict(R=15, T=0.07, O=11, C=22)
# a lake's name on the wiki where it differs from the label (for linking to its place card)
PLACE_NAME = {"Lake Dauthötter": "Lake Dauthötter", "Atkonaroq": "Lake Atkonaroq"}

STEP = 4.0            # river points every STEP units
AVOID_MARGIN = 4.0    # units clear of an avoided territory
MAX_BEND = 55         # degrees, measured across 8 units either side


def transform():
    """A function from illustrated-map per cent to atlas units, and its residuals at the control points."""
    import numpy as np
    from scipy.interpolate import RBFInterpolator
    c = json.loads(CONTROL.read_text(encoding="utf-8"))
    names = [n for n in c if n not in CONTROL_SKIP]
    A = np.array([c[n][0] for n in names], float)
    B = np.array([c[n][1] for n in names], float)
    tps = RBFInterpolator(A, B, kernel="thin_plate_spline", smoothing=1000.0 * len(A) / 50)
    return (lambda pts: tps(np.asarray(pts, float))), np.hypot(*(tps(A) - B).T)


def masks(path):
    import cv2
    import numpy as np
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    im = np.asarray(Image.open(path).convert("RGB")).astype(int)
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    river = cv2.dilate(((b > r + 30) & (b > g + 10)).astype(np.uint8), np.ones((3, 3), np.uint8))
    lake = ((b >= r + 20) & (b >= g + 10)).astype(np.float32)
    return river, lake


def find_lake(lake, opt):
    """The lake's outline(s) in per cent."""
    import cv2
    import numpy as np
    H, W = lake.shape
    p = {**LAKE_DEFAULTS, **opt}
    x0, x1, y0, y1 = p["box"]
    X0, X1, Y0, Y1 = int(x0 / 100 * W), int(x1 / 100 * W), int(y0 / 100 * H), int(y1 / 100 * H)
    m = lake[Y0:Y1, X0:X1]
    dens = cv2.boxFilter(m, -1, (2 * p["R"] + 1,) * 2, normalize=True, borderType=cv2.BORDER_CONSTANT)
    mask = ((dens > p["T"]) | (m > 0)).astype(np.uint8)
    disc = lambda n: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * n + 1,) * 2)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, disc(p["O"]))
    c = p["C"] + 2
    mask = cv2.morphologyEx(np.pad(mask, c), cv2.MORPH_CLOSE, disc(p["C"]))[c:-c, c:-c]
    for fx, fy, fr in p.get("fill", []):
        cv2.circle(mask, (int(fx / 100 * W) - X0, int(fy / 100 * H) - Y0), fr, 1, -1)
    _, lab = cv2.connectedComponents(mask, connectivity=8)
    ids = set()
    for sx, sy in p["seeds"]:
        x, y = int(sx / 100 * W) - X0, int(sy / 100 * H) - Y0
        v = np.bincount(lab[max(0, y - 25):y + 26, max(0, x - 25):x + 26].ravel(), minlength=2)
        v[0] = 0
        if v.max():
            ids.add(int(v.argmax()))
    lm = np.isin(lab, list(ids)).astype(np.uint8)
    cs, _ = cv2.findContours(lm, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    return [[((q[0][0] + X0) / W * 100, (q[0][1] + Y0) / H * 100) for q in cc] for cc in cs if cv2.contourArea(cc) > 400]


def trace(river, wps):
    """The river's line in per cent: from waypoint to waypoint along the cheapest path over the blue lines."""
    import numpy as np
    from scipy.sparse import coo_matrix, csgraph
    H, W = river.shape

    def snap(p, rad=45):
        x, y = int(p[0] / 100 * W), int(p[1] / 100 * H)
        ys, xs = np.nonzero(river[y - rad:y + rad, x - rad:x + rad])
        if not len(xs):
            return x, y
        i = np.argmin((xs - rad) ** 2 + (ys - rad) ** 2)
        return x - rad + xs[i], y - rad + ys[i]

    def route(p, q, pad=80):
        x0, y0 = int(min(p[0], q[0])) - pad, int(min(p[1], q[1])) - pad
        x1, y1 = int(max(p[0], q[0])) + pad, int(max(p[1], q[1])) + pad
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
        cost = np.where(river[y0:y1, x0:x1] > 0, 1.0, 25.0).ravel()
        h, w = y1 - y0, x1 - x0
        idx = np.arange(h * w).reshape(h, w)
        rows, cols, vals = [], [], []
        for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
            a = idx[0:h - dy, max(0, -dx):w - max(0, dx)].ravel()
            c = idx[dy:h, max(0, dx):w - max(0, -dx)].ravel()
            cw = (cost[a] + cost[c]) / 2 * (1.414 if dx and dy else 1)
            rows += [a, c]
            cols += [c, a]
            vals += [cw, cw]
        G = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(h * w,) * 2).tocsr()
        s = (int(p[1]) - y0) * w + int(p[0]) - x0
        t = (int(q[1]) - y0) * w + int(q[0]) - x0
        _, pred = csgraph.dijkstra(G, indices=s, return_predecessors=True)
        path = [t]
        while path[-1] != s and pred[path[-1]] >= 0:
            path.append(pred[path[-1]])
        return [(i % w + x0, i // w + y0) for i in reversed(path)]

    pts = [snap(w) for w in wps]
    path = []
    for p, q in zip(pts, pts[1:]):
        path += route(p, q)[(1 if path else 0):]
    path = np.array(path, float)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(path, axis=0).T))]
    s = np.arange(0, d[-1], 25.0)
    rp = np.c_[np.interp(s, d, path[:, 0]), np.interp(s, d, path[:, 1])]
    k = np.ones(7) / 7
    sm = np.c_[np.convolve(np.pad(rp[:, 0], 3, mode="edge"), k, "valid"),
               np.convolve(np.pad(rp[:, 1], 3, mode="edge"), k, "valid")]
    sm[0], sm[-1] = rp[0], path[-1]
    return sm / [W, H] * 100


def densify(pts, step=STEP):
    out = [list(pts[0])]
    for a, b in zip(pts, pts[1:]):
        n = max(1, math.ceil(math.dist(a, b) / step))
        out += [[a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n] for i in range(1, n + 1)]
    return out


def reach(pts, body, shore=None, near=None):
    """Make the line end just inside body (a polygon): cut it where it first enters, else run it on along its
    flow, else bend it onto the shore (or the part of the shore given) with one smooth curve."""
    from shapely.geometry import LineString, Point
    from shapely.ops import nearest_points
    n0 = max(1, len(pts) // 3)
    for i in range(n0, len(pts)):
        if body.contains(Point(pts[i])):
            seg = LineString([pts[i - 1], pts[i]]).intersection(body.boundary)
            q = min((c for g in getattr(seg, "geoms", [seg]) for c in g.coords), key=lambda c: math.dist(c, pts[i - 1]))
            dx, dy = pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]
            L = math.hypot(dx, dy) or 1
            return pts[:i] + [list(q), [q[0] + dx / L * 0.5, q[1] + dy / L * 0.5]]
    a, b = pts[max(0, len(pts) - 6)], pts[-1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1
    dx, dy = dx / L, dy / L
    if near is None:
        hit = LineString([b, (b[0] + dx * 60, b[1] + dy * 60)]).intersection(body)
        if not hit.is_empty:
            t = min(Point(b).distance(Point(c)) for g in getattr(hit, "geoms", [hit]) for c in g.coords) + 0.5
            return pts + [[b[0] + dx * t, b[1] + dy * t]]
    target = shore if shore is not None and not shore.is_empty else body.boundary
    q = nearest_points(Point(near) if near else Point(b), target)[1]
    rings = getattr(body.boundary, "geoms", [body.boundary])
    coast = min(rings, key=lambda g: g.distance(q))   # measure along one ring: positions on a multi-part line jump
    pos = coast.project(q)
    q = coast.interpolate(pos)
    t1, t2 = coast.interpolate(pos - 3), coast.interpolate(pos + 3)
    nx, ny = -(t2.y - t1.y), t2.x - t1.x
    nl = math.hypot(nx, ny) or 1
    nx, ny = nx / nl, ny / nl
    if not body.contains(Point(q.x + nx * 2, q.y + ny * 2)):
        nx, ny = -nx, -ny
    tx, ty = nx + dx, ny + dy
    tl = math.hypot(tx, ty) or 1
    tx, ty = tx / tl, ty / tl
    L = math.dist(b, (q.x, q.y))
    P1 = [b[0] + dx * L * 0.45, b[1] + dy * L * 0.45]
    P2 = [q.x - tx * L * 0.45, q.y - ty * L * 0.45]
    out = list(pts)
    for i in range(1, 25):
        u = i / 24
        w = [(1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u * u * (1 - u), u ** 3]
        out.append([w[0] * b[0] + w[1] * P1[0] + w[2] * P2[0] + w[3] * q.x,
                    w[0] * b[1] + w[1] * P1[1] + w[2] * P2[1] + w[3] * q.y])
    out.append([q.x + tx * 0.5, q.y + ty * 0.5])
    return out


def avoid(pts, polys, keep_end):
    """Push the line AVOID_MARGIN units clear of each polygon, then smooth what moved (leaving the ends alone)."""
    from shapely.geometry import Point
    from shapely.ops import nearest_points
    for _ in range(6):
        cum = [0]
        for a, b in zip(pts, pts[1:]):
            cum.append(cum[-1] + math.dist(a, b))
        moved = [False] * len(pts)
        for g in polys:
            for i, p in enumerate(pts):
                if cum[-1] - cum[i] < keep_end or cum[i] < 2:
                    continue
                pt = Point(p)
                inside = g.contains(pt)
                if inside or g.boundary.distance(pt) < AVOID_MARGIN:
                    q = nearest_points(pt, g.boundary)[1]
                    ox, oy = (q.x - p[0], q.y - p[1]) if inside else (p[0] - q.x, p[1] - q.y)
                    ol = math.hypot(ox, oy) or 1
                    pts[i] = [q.x + ox / ol * AVOID_MARGIN, q.y + oy / ol * AVOID_MARGIN]
                    moved[i] = True
        if not any(moved):
            break
        for _ in range(3):
            pts = [pts[0]] + [[(pts[i - 1][0] + 2 * pts[i][0] + pts[i + 1][0]) / 4,
                               (pts[i - 1][1] + 2 * pts[i][1] + pts[i + 1][1]) / 4]
                              if any(moved[max(0, i - 3):i + 4]) and cum[-1] - cum[i] >= keep_end else pts[i]
                              for i in range(1, len(pts) - 1)] + [pts[-1]]
    return pts


def bodies(data):
    """The sea (our sea territories and the seas beyond) and each territory, as shapely shapes."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    poly = lambda ps: unary_union([Polygon(p).buffer(0) for p in ps if len(p) >= 3])
    terr = {t["name"]: poly(t["polys"]) for t in data["territories"]}
    sea = unary_union([g for t, g in terr.items() if next(x for x in data["territories"] if x["name"] == t).get("sea")]
                      + [poly(data.get("world", {}).get("seas", []))])
    return sea, terr


def build_water(image, data):
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import polylabel
    from shapely.ops import unary_union
    to_atlas, res = transform()
    print(f"alignment: median {sorted(res)[len(res) // 2]:.1f} units at {len(res)} region names")
    river_mask, lake_mask = masks(image)
    sea, terr = bodies(data)
    lakes, lake_geo = {}, {}
    for name, opt in LAKES.items():
        rings = find_lake(lake_mask, opt)
        polys = []
        for ring in rings:
            g = Polygon(to_atlas(ring)).buffer(0).simplify(0.4).buffer(0.8).buffer(-0.8)
            for p in getattr(g, "geoms", [g]):
                if p.area > 4:
                    polys.append(p)
        g = unary_union(polys)
        for other in lake_geo.values():   # smoothing can make neighbours touch: keep them a little apart
            g = g.difference(other.buffer(1.5))
        polys = [p for p in getattr(g, "geoms", [g]) if p.area > 4]
        lake_geo[name] = unary_union(polys)
        lakes[name] = [[[round(x, 1), round(y, 1)] for x, y in p.exterior.coords[:-1]] for p in polys]
        print(f"lake {name}: {sum(p.area for p in polys):.0f} square units")
    lines = {}
    for name, opt in RIVERS.items():
        lines[name] = [list(map(float, p)) for p in to_atlas(trace(river_mask, opt["pts"]))]
    target = lambda spec: sea if spec == "sea" else lake_geo[spec.split(":", 1)[1]]
    for name, opt in RIVERS.items():
        pts = lines[name]
        if opt.get("start"):
            pts = reach(pts[::-1], target(opt["start"]))[::-1]
        if opt["to"] in ("sea",) or opt["to"].startswith("lake:"):
            shore = None
            if opt.get("mouth_in"):
                own = terr[opt["mouth_in"]]
                rest = unary_union([g for n, g in terr.items() if n != opt["mouth_in"] and not g.intersects(sea.buffer(-1))])
                shore = own.boundary.intersection(sea.buffer(3)).difference(rest.buffer(12))
            pts = reach(pts, target(opt["to"]), shore, opt.get("mouth_near"))
        lines[name] = pts
    for name, opt in RIVERS.items():   # tributaries, after every river has its mouth
        if not opt["to"].startswith("river:"):
            continue
        parent = opt["to"].split(":", 1)[1]
        line = LineString(lines[parent])
        t = lines[name]
        b0 = t[-1]
        q = line.interpolate(line.project(Point(b0)))
        while len(t) > 3 and math.dist(t[-1], (q.x, q.y)) < 10:   # room to curve in, no hook just before the join
            t.pop()
        b, a = t[-1], t[max(0, len(t) - 5)]
        hx, hy = b[0] - a[0], b[1] - a[1]
        hl = math.hypot(hx, hy) or 1
        hx, hy = hx / hl, hy / hl
        L = math.dist(b, (q.x, q.y))
        q = line.interpolate(line.project(Point(b[0] + hx * L, b[1] + hy * L)))   # where it is heading
        L = math.dist(b, (q.x, q.y))
        pos = line.project(q)
        d1, d2 = line.interpolate(pos - 2), line.interpolate(pos + 2)
        px, py = d2.x - d1.x, d2.y - d1.y
        pl = math.hypot(px, py) or 1
        tx, ty = hx + px / pl, hy + py / pl          # arrive between its own heading and the parent's flow
        tl = math.hypot(tx, ty) or 1
        tx, ty = tx / tl, ty / tl
        P1, P2 = [b[0] + hx * L * 0.4, b[1] + hy * L * 0.4], [q.x - tx * L * 0.4, q.y - ty * L * 0.4]
        for i in range(1, 13):
            u = i / 12
            w = [(1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u * u * (1 - u), u ** 3]
            t.append([w[0] * b[0] + w[1] * P1[0] + w[2] * P2[0] + w[3] * q.x,
                      w[0] * b[1] + w[1] * P1[1] + w[2] * P2[1] + w[3] * q.y])
        t[-1] = [q.x, q.y]
        pos, cum, pp = line.project(q), 0, lines[parent]
        for i in range(len(pp) - 1):
            seg = math.dist(pp[i], pp[i + 1])
            if cum + seg >= pos:
                pp.insert(i + 1, [q.x, q.y])
                break
            cum += seg
    for name, opt in RIVERS.items():
        pts = densify(lines[name])
        if opt.get("avoid"):
            pts = avoid(pts, [terr[t] for t in opt["avoid"]], 30 if opt.get("mouth_in") else 15)
        lines[name] = pts
    # a light final smoothing, keeping each river's ends and every point a tributary joins at
    fixed = {tuple(lines[n][-1]) for n, o in RIVERS.items() if o["to"].startswith("river:")}
    for name in lines:
        pts = lines[name]
        for _ in range(3):
            pts = [pts[0]] + [pts[i] if tuple(pts[i]) in fixed else
                              [(pts[i - 1][0] + 2 * pts[i][0] + pts[i + 1][0]) / 4,
                               (pts[i - 1][1] + 2 * pts[i][1] + pts[i + 1][1]) / 4] for i in range(1, len(pts) - 1)] + [pts[-1]]
        lines[name] = pts
    # tributary joins must survive densifying and avoiding: put each join point back on its parent
    for name, opt in RIVERS.items():
        if opt["to"].startswith("river:"):
            pp = lines[opt["to"].split(":", 1)[1]]
            j = min(range(len(pp)), key=lambda i: math.dist(pp[i], lines[name][-1]))
            lines[name] = densify(lines[name][:-1] + [list(pp[j])])
            lines[name][-1] = list(pp[j])
    places = place_index()
    out_rivers = []
    for name, opt in RIVERS.items():
        r = {"n": name, "pts": [[round(x, 2), round(y, 2)] for x, y in lines[name]], "to": opt["to"]}
        if opt.get("start"):
            r["from"] = opt["start"]
        if opt.get("minor"):
            r["minor"] = True
        if opt.get("bend"):
            r["bend"] = opt["bend"]
        if not opt.get("unnamed"):
            r["names"] = [list(x) for x in opt.get("names", [(name, 0.55)])]
            pl = [p for lab, _ in r["names"] for p in places.get(lab, [])]
            if pl:
                r["places"] = pl
        out_rivers.append(r)
    out_lakes = []
    for name, opt in LAKES.items():
        g = lake_geo[name]
        big = max(getattr(g, "geoms", [g]), key=lambda x: x.area)
        at = polylabel(big, 0.5)
        lk = {"n": name, "polys": lakes[name], "at": [round(at.x, 1), round(at.y, 1)],
              "box": [round(v, 1) for v in g.bounds]}
        if not opt.get("unnamed"):
            lk["label"] = True
            pl = places.get(PLACE_NAME.get(name, name), [])
            if pl:
                lk["places"] = pl
        out_lakes.append(lk)
    return {"rivers": out_rivers, "lakes": out_lakes}


def place_index():
    """{landmark name: [[territory, region], ...]} for the wiki's water landmarks (map/places.json)."""
    p = json.loads((MAP_DIR / "places.json").read_text(encoding="utf-8"))
    out: dict = {}
    for t, v in p.items():
        for x in v["places"]:
            if x["k"] == "landmark":
                out.setdefault(x["n"], []).append([t, x.get("r")])
    return out


def problems(water, data):
    """What would look wrong: [(key, message)]."""
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import unary_union
    sea, terr = bodies(data)
    lake = {lk["n"]: unary_union([Polygon(p).buffer(0) for p in lk["polys"]]) for lk in water["lakes"]}
    rivers = {r["n"]: r for r in water["rivers"]}
    body = lambda spec: sea if spec == "sea" else lake.get(spec.split(":", 1)[1])
    out = []
    for name, g in lake.items():
        if g.is_empty:
            out.append((name, f"{name} has no outline."))
        elif g.intersection(sea).area > 0.05 * g.area:
            out.append((name, f"{name} lies {g.intersection(sea).area / g.area:.0%} in the sea."))
    for a in lake:
        for b in lake:
            if a < b and lake[a].intersects(lake[b]):
                out.append((f"{a}|{b}", f"Lakes {a} and {b} overlap."))
    for n, r in rivers.items():
        p = r["pts"]
        if len(p) < 2:
            out.append((n, f"{n} has no line."))
            continue
        step = max(math.dist(a, b) for a, b in zip(p, p[1:]))
        if step > 6:
            out.append((n, f"{n} has a gap: a step of {step:.1f} units."))
        to = r["to"]
        if to.startswith("river:"):
            par = rivers.get(to.split(":", 1)[1])
            if not par or not any(math.dist(p[-1], q) < 0.01 for q in par["pts"]):
                out.append((n, f"{n} does not meet the {to.split(':', 1)[1]}."))
        else:
            g = body(to)
            if g is None or (not g.contains(Point(p[-1])) and Point(p[-1]).distance(g) > 0.5):
                out.append((n, f"{n} stops {Point(p[-1]).distance(g) if g is not None else 0:.1f} units short of {to}."))
        if r.get("from"):
            g = body(r["from"])
            if g is None or (not g.contains(Point(p[0])) and Point(p[0]).distance(g) > 0.5):
                out.append((n, f"{n} does not leave {r['from']}."))
        # crossing water it shouldn't: the sea (except its own mouth), or a lake it doesn't start or end in
        own = {r.get("from"), to}
        cum = [0]
        for a, b in zip(p, p[1:]):
            cum.append(cum[-1] + math.dist(a, b))
        for spec, g in [("sea", sea)] + [(f"lake:{k}", v) for k, v in lake.items()]:
            wet = [i for i, q in enumerate(p) if g.contains(Point(q))]
            if spec in own:
                wet = [i for i in wet if 3 < cum[i] < cum[-1] - 3]
            if wet:
                where = [round(v) for v in p[wet[0]]]
                out.append((n, f"{n} crosses {'the sea' if spec == 'sea' else spec[5:]} at {where}."))
        t, at = sharpest(p)
        if t > r.get("bend", MAX_BEND):
            out.append((n, f"{n} bends {t:.0f} degrees at {[round(v) for v in at]}."))
        if not LineString(p).is_simple:
            out.append((n, f"{n} crosses itself."))
    ends = {n: r["pts"][-1] for n, r in rivers.items() if r["to"] == "sea"}
    for a in ends:
        for b in ends:
            if a < b and math.dist(ends[a], ends[b]) < 12:
                out.append((f"{a}|{b}", f"{a} and {b} reach the sea {math.dist(ends[a], ends[b]):.0f} units apart."))
    return out


def sharpest(p):
    cum = [0]
    for a, b in zip(p, p[1:]):
        cum.append(cum[-1] + math.dist(a, b))
    worst = (0, p[0])
    j = 0
    for i in range(len(p)):
        while j < i and cum[i] - cum[j + 1] >= 8:
            j += 1
        if cum[i] - cum[j] < 8:
            continue
        k = next((k for k in range(i, len(p)) if cum[k] - cum[i] >= 8), None)
        if k is None:
            break
        a = math.atan2(p[i][1] - p[j][1], p[i][0] - p[j][0])
        c = math.atan2(p[k][1] - p[i][1], p[k][0] - p[i][0])
        t = abs((c - a + math.pi) % (2 * math.pi) - math.pi) * 180 / math.pi
        if t > worst[0]:
            worst = (t, p[i])
    return worst


def load():
    return json.loads(WATER.read_text(encoding="utf-8")) if WATER.exists() else {"rivers": [], "lakes": []}


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    data = json.loads((MAP_DIR / "data.json").read_text(encoding="utf-8"))
    water = build_water(argv[1], data)
    bad = problems(water, data)
    for _, msg in bad:
        print("PROBLEM:", msg)
    text = json.dumps(water, ensure_ascii=False, separators=(",", ":"))
    WATER.write_text(text, encoding="utf-8")
    print(f"wrote {WATER} ({len(text) // 1024} KB): {len(water['rivers'])} rivers, {len(water['lakes'])} lakes,"
          f" {len(bad)} problems")


if __name__ == "__main__":
    main(sys.argv)
