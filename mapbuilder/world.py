"""The seas around the Empire, from the wiki's Tactical Master Map.

    python3 -m mapbuilder.world        # downloads the map (cached in .cache, never committed) and writes map/world.json

Our territory outlines come from this map's imagemap, so its pixels line up with ours exactly (the cached copy is a
scaled-down thumbnail; the scale is found by matching our outlines to its grey Imperial land). The map draws open
sea as a teal wave pattern and the far north beyond Otkodov as black stripes. Both are turned into polygons, minus
the territories already on our map, and stored in map/world.json as {"seas": [[[x, y], ...], ...]} in our units.
The build reads that file; it is derived from Profound Decisions' map art (non-commercial use, credited), and the
image itself is never stored.
"""
from __future__ import annotations

import json
import sys

import cv2
import numpy as np

from scraper.common import Api

from .geometry import MAP_DIR
from .imagetools import download

OUT = MAP_DIR / "world.json"
TITLE = "File:Tactical Master Map.png"


def main() -> int:
    img = cv2.imread(str(download(Api(), TITLE)))
    h, w = img.shape[:2]
    data = json.loads((MAP_DIR / "data.json").read_text())
    terrs = data["territories"]
    # scale between our units and this copy: the one at which our Imperial outlines cover its grey land best
    grey = (np.abs(img.astype(int) - 178).max(axis=2) < 6).astype(np.uint8)
    def cover(s):
        m = np.zeros((h, w), np.uint8)
        for t in terrs:
            if t.get("imperial") and not t.get("sea"):
                for p in t["polys"]:
                    cv2.fillPoly(m, [np.round(np.array(p) * s).astype(np.int32)], 1)
        return (m & grey).sum() / max(1, m.sum())
    s = max(np.linspace(0.3, 1.2, 91), key=cover)
    s = max(np.linspace(s - 0.01, s + 0.01, 21), key=cover)
    b, g, r = (img[..., i].astype(int) for i in range(3))
    teal = (((b - r) > 80) & ((g - r) > 70) & (b > 120)).astype(np.uint8) * 255
    sea = cv2.morphologyEx(teal, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    ours = np.zeros((h, w), np.uint8)
    for t in terrs:
        for p in t["polys"]:
            cv2.fillPoly(ours, [np.round(np.array(p) * s).astype(np.int32)], 255)
    ours = cv2.dilate(ours, np.ones((3, 3), np.uint8))
    dark = (((b < 80) & (g < 80) & (r < 80)).astype(np.uint8) * 255) & ~cv2.dilate(ours, np.ones((7, 7), np.uint8))
    north = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((15, 3), np.uint8))
    north = cv2.morphologyEx(north, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    mask = (sea | north) & ~ours
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask)
    keep = np.zeros_like(mask)
    for i in range(1, n):
        if st[i, cv2.CC_STAT_AREA] > 4000:  # drop the legend's teal lettering and specks
            keep[lab == i] = 255
    cs, hier = cv2.findContours(keep, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    polys = []
    for c in cs:
        c = cv2.approxPolyDP(c, 1.5, True)
        if len(c) >= 3 and cv2.contourArea(c) > 200:
            polys.append([[round(float(x) / s, 1), round(float(y) / s, 1)] for x, y in c[:, 0]])
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    old.update({"source": TITLE, "scale": round(float(s), 4), "tseas": polys})  # keeps mapbuilder.coast's work
    old.setdefault("seas", polys)  # until a community trace replaces them
    OUT.write_text(json.dumps(old, separators=(",", ":")))
    print(f"world: {len(polys)} sea outlines (with holes) at scale {s:.4f} -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
