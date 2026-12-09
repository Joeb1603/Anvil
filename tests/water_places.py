"""Every lake, pool, mere or spring the wiki names as a place should have water drawn in its region.

    python3 tests/water_places.py        # exits non-zero if one is missing

Reads the wiki's landmarks (map/places.json) whose name or note speaks of a lake, pool, mere, tarn or spring, and
checks a lake in map/water.json lies in that region, or links to it. Places the wiki's maps don't
draw any water for are listed in NOT_DRAWN, each with the reason; anything else missing is a lake we haven't traced.
"""
import json
import re
import sys
from pathlib import Path

from shapely.geometry import Polygon
from shapely.ops import unary_union

MAP = Path(__file__).resolve().parent.parent / "map"
WORDS = re.compile(r"\b(lakes?|pools?|mere|tarn|lagoon|springs?|fountain)\b", re.I)
NOT_WATER = re.compile(r"\b(spring regio|spring of|Burden of Inga Tarn|Tarn Valley|White Fountain)\b", re.I)
# (name, region): why there's no water for it on our map
NOT_DRAWN = {
    ("Pool of Syrene", "Syrwatch"): "no pool drawn on the illustrated map",
    ("Syrene", "Syrwatch"): "a town; its pool isn't drawn",
    ("Looking Glass Lake", "Holmauer"): "a lake in a park, not drawn",
    ("Duskwater Tarry", "Westwood"): "a steading; its lake isn't drawn",
    ("Darkwater Pool", "Holtford"): "not drawn",
    ("Halls of Knowledge", "Peregro"): "a ruin by a hot lake that isn't drawn",
    ("Glorious Fountain of Dawn and Dusk", "Peregro"): "a fountain",
    ("Still Pools", "Visoko"): "hot springs in Tsark, not drawn",
    ("Merak Falls", "Visoko"): "Lake Tsark is off the illustrated map",
    ("Crown of Bastasor", "Bastasor"): "not drawn on the illustrated map",
    ("White Lake", "Pakaanan's Pass"): "a small mountain lake, not drawn",
    ("Sasuihk", "Yurah"): "a mountain pool, not drawn",
    ("Bountiful Autumn", "Occursion"): "two lakes inside a regio, not drawn",
    ("Rushring", "Grey Fens"): "a stone circle in a dead mere, not drawn",
    ("Greywater", "North Fens"): "a town (the name only)",
    ("Garden of Falling Snow", "Kalpamark"): "hot springs in the peaks, not drawn",
    ("The Great Sinkhole", "Goldglades"): "its lake lies at the bottom of the sinkhole, drawn as the Great Sinkhole",
    ("Lorenzo's Deep Pockets", "Wood Heath"): "the Great Sinkhole",
    ("Lorenzo's Deep Pockets", "Vardstein Vale"): "the Great Sinkhole",
}


def main():
    places = json.loads((MAP / "places.json").read_text(encoding="utf-8"))
    data = json.loads((MAP / "data.json").read_text(encoding="utf-8"))
    water = json.loads((MAP / "water.json").read_text(encoding="utf-8"))
    regions = {}
    for t in data["territories"]:
        for r in t["regions"]:
            g = unary_union([Polygon(p).buffer(0) for p in r["polys"] if len(p) > 2])
            regions[r["name"]] = g if r["name"] not in regions else regions[r["name"]].union(g)
    wet = unary_union([Polygon(p).buffer(0) for l in water["lakes"] for p in l["polys"]])
    # water that links to a region (by its place card) counts there, wherever the two maps put that region
    linked = {tuple(pl)[1] for x in water["lakes"] for pl in x.get("places", [])}
    seen, bad, checked = set(), [], 0
    for v in places.values():
        for o in v.get("places", []):
            if not isinstance(o, dict) or o.get("k") not in ("landmark", "town"):
                continue
            n, r, text = o.get("n", ""), o.get("r", ""), o.get("n", "") + " " + o.get("note", "")
            if not WORDS.search(text) or NOT_WATER.search(text) or (n, r) in seen:
                continue
            seen.add((n, r))
            if (n, r) in NOT_DRAWN:
                continue
            checked += 1
            g = regions.get(r)
            if r in linked:
                continue
            if g is None:
                bad.append(f"{n} ({r}): no such region on our map")
            elif not g.intersects(wet):
                bad.append(f"{n} ({r}): no lake drawn in {r} ({o.get('note', '')})")
    for b in bad:
        print("MISSING:", b)
    print(f"water places: {checked} checked, {len(NOT_DRAWN)} known not drawn, {len(bad)} missing")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
