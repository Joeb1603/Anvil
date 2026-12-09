"""Rivers and lakes, traced from the wiki's illustrated master map.

    python3 -m mapbuilder.water PATH/TO/Map-illustrated-superdetailed-full.png   # writes map/water.json

Only lines and outlines are traced; the map itself is never stored or shown. The illustrated map is lined up with
ours through the region names it writes (map/water_control.json: where each name sits on it, in per cent, and the
centre of that region on our map), with a smoothed thin-plate spline. A few lands the master map leaves blank
(Skallahn, Mareave, the Salt Flats, the Forest of Ulnak) take their water from the wiki's map of that territory (REGIONAL; looked for
beside the master map), lined up the same way by its region names (map/water_control_regional.json, affine).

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
# the wiki's territory maps that show water the master map leaves out (lands at or beyond its edge), drawn in black
# ink: their file name's start, lined up with our map by where each writes its region names (per cent of the image)
REGIONAL = {"Mareave": "Mareave.png", "Skallahn": "Skallahn-map.png", "Salt Flats of Sanath": "Salt_Flats_of_Sanath_Regions.png",
            "Forest of Ulnak": "Forest_of_Ulnak_regions.png"}
REGIONAL_CONTROL = MAP_DIR / "water_control_regional.json"
CONTROL_SKIP = ["Skymark", "West Marsh", "Goldglades", "Torres", "Lightsea", "Calvos Sound"]  # atlas seeds off-centre

# name: waypoints (illustrated map, per cent, in the direction of flow), where it ends, and options:
#   to: "sea" | "lake:NAME" | "river:NAME" | "none" (ends where the map's line ends: a waterfall's foot, a marsh); start: "lake:NAME" | "sea" (rivers that leave a lake or sea)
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
    "Vassa": dict(pts=[(44.55, 65.0), (44.67, 66.87), (44.58, 68.95), (44.85, 71.15), (45.77, 73.35)], to="sea",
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
    "Ulvenwater": dict(pts=[(62.65, 48.9), (64.3, 49.6), (66.0, 49.9), (67.7, 49.8), (68.8, 49.0), (70.5, 47.7)], to="sea"),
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
    # smaller streams, added after a sweep of every blue line on the map
    "Westmere channel": dict(pts=[(29.15, 54.2), (28.8, 54.25), (28.4, 54.15), (28.3, 53.5), (28.2, 52.0), (27.9, 51.0),
                                  (27.85, 50.85)], start="lake:Westmere", to="sea", minor=True, fine=True, unnamed=True,
                             bend=90),   # turns north out of the lake towards the Gullet
    "Greywater stream": dict(pts=[(27.85, 55.75), (27.4, 55.0), (27.8, 54.5), (28.3, 54.2)],
                             to="river:Westmere channel", minor=True, fine=True, unnamed=True, bend=90),   # a meandering fen stream
    "Vallorberg stream": dict(pts=[(15.7, 58.95), (16.1, 57.6), (16.7, 56.5), (17.3, 55.6)], to="river:Volg",
                              minor=True, fine=True, unnamed=True),
    "Madeiras stream": dict(pts=[(46.6, 62.4), (47.6, 63.0), (48.6, 63.1), (49.35, 63.7), (49.3, 64.4), (49.5, 65.0)],
                            to="river:Gancio", minor=True, fine=True, unnamed=True, bend=70),
    "Rhonwen's Fall stream": dict(pts=[(56.2, 56.85), (56.05, 57.8), (55.9, 58.25), (55.55, 58.35)], to="river:Gancio",
                                  minor=True, fine=True, unnamed=True),
    "Fishguard stream": dict(pts=[(57.5, 69.45), (57.05, 70.3), (56.75, 71.9), (56.3, 73.5), (55.8, 74.0)], to="sea",
                             minor=True, fine=True, unnamed=True),
    "Woodwych stream": dict(pts=[(56.18, 69.6), (56.5, 70.8), (56.75, 71.8)], to="river:Fishguard stream", minor=True, fine=True,
                            unnamed=True),
    "Vigilant Swan stream": dict(pts=[(67.25, 66.85), (67.38, 67.15), (67.45, 67.35)], to="river:Haros", minor=True,
                                 fine=True, unnamed=True),
    "Chalcis stream": dict(pts=[(70.55, 66.15), (71.0, 66.4), (71.3, 66.65)], to="none", minor=True, fine=True,
                           unnamed=True),
    "Highwatch stream": dict(pts=[(69.25, 72.4), (69.6, 72.6), (69.4, 73.2), (68.8, 73.4), (68.2, 74.0)], to="river:Haros",
                             minor=True, fine=True, unnamed=True),
    "Morass stream": dict(pts=[(76.75, 53.85), (77.4, 54.05), (77.95, 54.75)], to="lake:Barren Sea", minor=True, fine=True,
                          unnamed=True),
    "Saltmarsh stream": dict(pts=[(90.85, 57.2), (91.6, 56.85), (91.95, 56.3), (91.9, 55.6), (91.5, 55.0), (91.85, 53.9)],
                             to="river:Nameless River east", minor=True, fine=True, unnamed=True),
    "Saltmarsh west stream": dict(pts=[(89.7, 56.4), (90.3, 56.05), (91.0, 55.6), (91.5, 55.25)],
                                  to="river:Saltmarsh stream", minor=True, fine=True, unnamed=True),
    "Saltmarsh east stream": dict(pts=[(92.6, 56.6), (92.55, 55.9), (92.0, 55.6)], to="river:Saltmarsh stream",
                                  minor=True, fine=True, unnamed=True),
    "Bleaks stream": dict(pts=[(87.3, 64.5), (88.0, 65.6), (89.4, 66.2), (89.9, 66.0)], to="river:Feverwater outflow",
                          minor=True, fine=True, unnamed=True),
    "Eastring stream": dict(pts=[(86.0, 69.2), (87.2, 67.6), (88.5, 66.9), (89.6, 66.6)], to="river:Feverwater outflow",
                            minor=True, fine=True, unnamed=True),
    "Night Quarry stream": dict(pts=[(58.45, 28.95), (59.3, 29.15), (60.1, 29.7)], to="lake:Coldmere", minor=True, fine=True,
                                unnamed=True),
    "Tinfjalla falls": dict(pts=[(62.65, 28.05), (62.45, 28.8), (62.3, 29.35)], to="lake:Coldmere", minor=True,
                            fine=True, unnamed=True, bend=75),   # turns to the lake at the foot of the falls
    "Jura falls": dict(pts=[(57.55, 26.8), (57.85, 27.95)], to="none", minor=True, fine=True, unnamed=True),
    "Fort Braydon stream": dict(pts=[(39.15, 69.6), (39.5, 70.1), (40.3, 70.2), (42.3, 70.3),
                                     (44.5, 72.4)], to="river:Vassa", minor=True, fine=True, unnamed=True),
    "Braydon's Jasse stream": dict(pts=[(40.5, 71.85), (41.5, 71.65), (42.4, 71.6), (43.3, 71.9)],
                                   to="river:Fort Braydon stream", minor=True, fine=True, unnamed=True),
    "Braydon's Jasse falls": dict(pts=[(37.3, 70.5), (37.5, 71.6)], to="none", minor=True, fine=True, unnamed=True),
    "Freemoor stream": dict(pts=[(40.45, 60.75), (41.45, 61.1), (41.6, 62.2), (42.35, 62.95), (43.0, 63.05), (43.65, 63.05)],
                            to="none", minor=True, fine=True, unnamed=True, bend=70),
    "Zenith stream": dict(pts=[(75.15, 76.65), (75.35, 77.85), (76.0, 78.2), (76.9, 78.1), (77.5, 78.9), (77.8, 79.6),
                               (77.8, 80.4)], to="none", minor=True, fine=True, unnamed=True, bend=100),   # from the Caeli falls
    "Lustri falls": dict(pts=[(77.45, 74.45), (77.55, 75.6), (77.6, 76.3), (77.4, 77.2), (77.1, 78.0)],
                         to="river:Zenith stream", minor=True, fine=True, unnamed=True),
    "Willstone falls": dict(pts=[(72.75, 81.15), (72.5, 82.2), (72.4, 83.0)], to="none", minor=True, fine=True, unnamed=True),
    "Silver Clouds stream": dict(pts=[(53.45, 54.5), (53.9, 54.55), (54.15, 54.95), (54.3, 55.45)], start="lake:Pool of Silver Clouds",
                                 to="river:Gancio", minor=True, fine=True, unnamed=True),   # the pool's outflow
    "Isavorthor falls": dict(pts=[(49.6, 13.5), (49.3, 14.3), (48.9, 14.8)], to="lake:Isavorthor lakes", minor=True,
                             fine=True, unnamed=True),
    # from the wiki's territory maps (src), for lands the master map leaves blank; placed by hand through their points
    # (Skallahn's map also has two rivers running into a fjord our coast doesn't have; they are left out)
    "Iron Stand stream": dict(src="Skallahn", pts=[(66.5, 47.0), (67.6, 46.8), (68.5, 47.3), (69.2, 48.4), (70.5, 48.8),
                                                   (72.0, 49.4), (73.5, 50.0), (75.0, 49.8), (77.0, 50.0), (78.5, 49.5),
                                                   (80.0, 49.0), (82.5, 48.5)], to="lake:Lansipari", minor=True,
                              unnamed=True),
    "Tannkipari stream": dict(src="Skallahn", pts=[(73.5, 56.8), (75.0, 56.1), (76.5, 55.4), (77.8, 54.2), (79.0, 53.0),
                                                   (80.5, 52.2), (82.5, 51.6)], to="lake:Lansipari", minor=True,
                              unnamed=True),
    "Tannkipari south stream": dict(src="Skallahn", pts=[(74.6, 59.4), (75.6, 58.0), (76.3, 56.5), (76.9, 55.5)],
                                    to="river:Tannkipari stream", minor=True, unnamed=True),
    "Stark stream": dict(src="Skallahn", pts=[(75.5, 66.5), (76.6, 65.4), (77.2, 64.0), (78.3, 63.2), (78.8, 61.2),
                                              (79.6, 59.6), (80.8, 58.6), (82.0, 57.8)], to="lake:Lansipari", minor=True,
                         unnamed=True),
    "Ohwinn": dict(src="Mareave", pts=[(69.0, 65.8), (66.0, 65.2), (63.0, 64.0), (60.0, 63.0), (56.0, 62.0), (52.0, 61.3),
                                       (47.0, 60.8), (43.0, 60.3), (41.2, 60.5)], to="sea", mouth_in="Mareave"),
    "Clisearn stream": dict(src="Mareave", pts=[(60.3, 55.7), (60.5, 57.5), (59.5, 59.0), (57.0, 59.8), (54.0, 60.4),
                                                (51.5, 60.9)], to="river:Ohwinn", minor=True, unnamed=True),
    "Blood River": dict(src="Mareave", pts=[(49.5, 71.0), (48.0, 70.6), (47.0, 70.3), (46.0, 71.3), (44.5, 71.5),
                                            (43.5, 71.0), (42.3, 71.1), (41.3, 71.0)], start="lake:Fioroult lake",
                        to="sea", mouth_in="Mareave", minor=True),
    # (Ayereed's map has rivers too, but they reach inlets our outline of Ayereed doesn't have: left out too)
}

# name: seeds (per cent), box (x0, x1, y0, y1 per cent) the lake lies inside, options for find_lake; unnamed lakes
# get no label. A lake's hatching is found by density (R: window radius px, T: share of blue), opened by O px (to
# cut off rivers), closed by C px (to swallow labels written on it); fill paints water under a label. A small lake drawn
# only as an outline (outline=True) is the inside of its shore line (seal: lines closing gaps where the shore is hidden;
# pad: start the fill from a clear border; ink: a lake drawn in black ink, not blue; single: keep only the largest piece).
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
    "Sarda south lake": dict(seeds=[(28.6, 32.3)], box=(27.9, 29.3, 31.3, 33.7), outline=True, unnamed=True),
    "Lake Karnakadatha": dict(seeds=[(20.3, 24.5)], box=(18.9, 21.7, 22.5, 26.4)),   # in Skyfall Waste
    "Lake Nutjuitoq": dict(seeds=[(27.5, 23.5)], box=(22.5, 31.5, 20.2, 27.8)),
    "Boras lake": dict(seeds=[(43.05, 21.6)], box=(42.6, 43.6, 20.9, 22.5), outline=True, unnamed=True),
    "Isavorthor lakes": dict(seeds=[(46.95, 14.2), (47.7, 14.5), (48.5, 15.05)], box=(46.6, 48.9, 12.9, 16.2),
                             outline=True, close=9, unnamed=True),
    "Fioroult lake": dict(src="Mareave", seeds=[(54.0, 70.3)], box=(49.6, 57.0, 68.8, 72.4), outline=True, unnamed=True),
    "Sydathian Fens pool": dict(src="Salt Flats of Sanath", seeds=[(38.5, 36.5)], box=(35.0, 43.5, 33.8, 38.8),
                                outline=True, unnamed=True),
    "Luhguren lake": dict(seeds=[(73.8, 20.4)], box=(66.8, 77.0, 15.0, 24.0), outline=True, close=7, unnamed=True,
                          seal=[[(73.18, 23.11), (74.5, 22.9), (75.79, 21.69)]]),   # its south shore is under the name
    "Wittal pond": dict(pad=True, seeds=[(35.6, 53.15)], box=(34.95, 36.5, 52.55, 53.8), outline=True, unnamed=True,
                        seal=[[(36.27, 52.95), (36.3, 53.6), (35.97, 53.64)]]),   # its east bank is under a tree, its south end under a label
    "Hot Springs of Taniki": dict(pad=True, seeds=[(28.8, 35.05)], box=(28.45, 29.15, 34.82, 35.22), outline=True, open=0.3),
    "Kvanatal spring": dict(pad=True, seeds=[(47.4, 24.1)], box=(46.98, 47.65, 23.92, 24.33), outline=True, open=0.3, unnamed=True),
    "Keyursal crater lake": dict(pad=True, ink=True, seeds=[(69.15, 20.85)], box=(68.75, 71.2, 19.3, 21.6), outline=True,
                                 unnamed=True),   # drawn in black ink, round a magical site (a star fell there)
    "The Broken Crater": dict(src="Forest of Ulnak", seeds=[(49.5, 51.5)], box=(46.0, 60.0, 49.0, 57.5), outline=True, open=1.6, single=True,
                              seal=[[(58.6, 53.6), (58.9, 56.0)]]),   # where it runs out east as a river
    "Pool of Silver Clouds": dict(seeds=[(52.85, 54.2)], box=(52.4, 53.42, 53.8, 54.6), outline=True, open=1.1),
}
LAKE_DEFAULTS = dict(R=15, T=0.07, O=11, C=22)
# a lake's name on the wiki where it differs from the label (for linking to its place card)
PLACE_NAME = {"Lake Dauthötter": "Lake Dauthötter", "Atkonaroq": "Lake Atkonaroq",
              "Hot Springs of Taniki": "The Hot Springs of Taniki"}   # (else the label itself)

STEP = 4.0            # river points every STEP units
AVOID_MARGIN = 4.0    # units clear of an avoided territory
MAX_BEND = 55         # degrees, measured across 8 units either side
MAX_HOOK = 100        # degrees, measured across 1.5 units either side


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


def regional_transform(terr, data):
    """A function from per cent of that territory's map to atlas units (affine: these maps are small and their
    names few), and its residuals at the region names."""
    import numpy as np
    pts = json.loads(REGIONAL_CONTROL.read_text(encoding="utf-8"))[terr]
    cent = {r["name"]: r["centre"] for t in data["territories"] if t["name"] == terr for r in t["regions"]}
    A = np.array(list(pts.values()), float)
    B = np.array([cent[n] for n in pts], float)
    M, *_ = np.linalg.lstsq(np.c_[A, np.ones(len(A))], B, rcond=None)
    f = lambda q: np.c_[np.asarray(q, float), np.ones(len(q))] @ M
    return f, np.hypot(*(f(A) - B).T)


def ink_mask(path):
    """The dark lines of a black-ink map, for its lakes' shore lines."""
    import numpy as np
    from PIL import Image
    im = np.asarray(Image.open(path).convert("L")).astype(int)
    return (im < 128).astype(np.float32)


_ink = {}
def image_ink(path):
    if path not in _ink:
        _ink[path] = ink_mask(path)
    return _ink[path]


def hand_line(pts):
    """A river placed by hand (on a black-ink map, where lines can't be told apart by colour): a smooth curve
    through its points (Catmull-Rom), about a unit apart."""
    out = []
    P = [pts[0]] + list(pts) + [pts[-1]]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        n = max(2, math.ceil(math.dist(p1, p2)))
        for k in range(n):
            t = k / n
            out.append([0.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t * t
                               + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t ** 3) for j in (0, 1)])
    return out + [list(pts[-1])]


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
    if p.get("outline"):   # a small lake drawn as an outline only: the inside of its shore line
        k = p.get("close", 5)   # closes small breaks in the shore line
        shore = cv2.morphologyEx((m > 0).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
        for line in p.get("seal", []):   # shore hidden under a name or trees: drawn in by hand (per cent)
            q = np.array([(int(x / 100 * W) - X0, int(y / 100 * H) - Y0) for x, y in line], np.int32)
            cv2.polylines(shore, [q], False, 1, 3)
        e = 1 if p.get("src") or p.get("pad") else 0   # a clear border, so the fill gets round a shore touching the box
        filled = np.pad(shore, e)
        flood = np.zeros((filled.shape[0] + 2, filled.shape[1] + 2), np.uint8)
        cv2.floodFill(filled, flood, (0, 0), 1)
        inside = (filled[e:filled.shape[0] - e, e:filled.shape[1] - e] == 0) | (shore > 0)
        _, lab = cv2.connectedComponents(inside.astype(np.uint8), connectivity=8)
        ids = {int(lab[int(sy / 100 * H) - Y0, int(sx / 100 * W) - X0]) for sx, sy in p["seeds"]} - {0}
        lm = np.isin(lab, list(ids)).astype(np.uint8)
        cs, _ = cv2.findContours(lm, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        return [[((q[0][0] + X0) / W * 100, (q[0][1] + Y0) / H * 100) for q in cc] for cc in cs if cv2.contourArea(cc) > 60]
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


def trace(river, wps, fine=False):
    """The river's line in per cent: from waypoint to waypoint along the cheapest path over the blue lines. A small
    stream (fine) keeps its bends: sampled closer and smoothed less."""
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
    step, n = (8.0, 2) if fine else (25.0, 3)
    s = np.arange(0, d[-1], step)
    rp = np.c_[np.interp(s, d, path[:, 0]), np.interp(s, d, path[:, 1])]
    k = np.ones(2 * n + 1) / (2 * n + 1)
    sm = np.c_[np.convolve(np.pad(rp[:, 0], n, mode="edge"), k, "valid"),
               np.convolve(np.pad(rp[:, 1], n, mode="edge"), k, "valid")]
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
    from pathlib import Path
    srcs = {o["src"] for o in list(RIVERS.values()) + list(LAKES.values()) if o.get("src")}
    regional = {}
    for terr in srcs:
        found = sorted(Path(image).parent.glob(REGIONAL[terr] + "*"))
        if not found:
            sys.exit(f"{REGIONAL[terr]} isn't beside {image}: it's needed for the water of {terr}")
        f, r = regional_transform(terr, data)
        regional[terr] = (f, ink_mask(found[0]))
        print(f"alignment of the {terr} map: worst {max(r):.1f} units at {len(r)} region names")
    sea, terr = bodies(data)
    lakes, lake_geo = {}, {}
    for name, opt in LAKES.items():
        f, m = regional[opt["src"]] if opt.get("src") else (to_atlas, image_ink(image) if opt.get("ink") else lake_mask)
        rings = find_lake(m, opt)
        polys = []
        for ring in rings:
            g = Polygon(f(ring)).buffer(0).simplify(0.4).buffer(0.8).buffer(-0.8)
            if opt.get("outline"):   # a small drawn outline: also drop thin spikes where a line touches it
                g = g.buffer(-opt.get("open", 0.7)).buffer(opt.get("open", 0.7))
            for p in getattr(g, "geoms", [g]):
                if p.area > 4:
                    polys.append(p)
        g = unary_union(polys)
        for other in lake_geo.values():   # smoothing can make neighbours touch: keep them a little apart
            g = g.difference(other.buffer(1.5))
        polys = [p for p in getattr(g, "geoms", [g]) if p.area > 4]
        if opt.get("single"):   # one body of water: drop scraps the shore line's breaks leave
            polys = [max(polys, key=lambda p: p.area)]
        lake_geo[name] = unary_union(polys)
        # drawn as smooth curves through their points, so a point every unit or so is plenty (buffering adds many)
        lakes[name] = [[[round(x, 1), round(y, 1)] for x, y in p.simplify(0.25).exterior.coords[:-1]] for p in polys]
        print(f"lake {name}: {sum(p.area for p in polys):.0f} square units")
    lines = {}
    for name, opt in RIVERS.items():
        if opt.get("src"):
            lines[name] = hand_line([list(map(float, p)) for p in regional[opt["src"]][0](opt["pts"])])
        else:
            lines[name] = [list(map(float, p)) for p in to_atlas(trace(river_mask, opt["pts"], opt.get("fine", False)))]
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
    # tributary joins must survive densifying and avoiding (which can move the parent a few units): find where the
    # parent now is, put a point there on both lines, and ease the tributary's last stretch across to it
    for name, opt in RIVERS.items():
        if opt["to"].startswith("river:"):
            pp = lines[opt["to"].split(":", 1)[1]]
            t = lines[name]
            pl = LineString(pp)
            pos = pl.project(Point(t[-1]))
            q = pl.interpolate(pos)
            j = min(range(len(pp)), key=lambda i: math.dist(pp[i], (q.x, q.y)))
            if math.dist(pp[j], (q.x, q.y)) < 0.3:
                q = Point(pp[j])
            else:
                k = next(i for i in range(1, len(pp)) if pl.project(Point(pp[i])) >= pos)
                pp.insert(k, [q.x, q.y])
            dx, dy = q.x - t[-1][0], q.y - t[-1][1]
            cum = [0]
            for a, b in zip(t[::-1], t[::-1][1:]):
                cum.append(cum[-1] + math.dist(a, b))
            ease = 12.0
            for i in range(len(t)):
                w = max(0.0, 1 - cum[len(t) - 1 - i] / ease)
                w = w * w * (3 - 2 * w)
                t[i] = [t[i][0] + dx * w, t[i][1] + dy * w]
            t[-1] = [q.x, q.y]
            lines[name] = t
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
        elif to != "none":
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
        t, at = sharpest(p, 1.5)   # a tiny hook or a line doubling back, too small for the bend check to see
        if t > MAX_HOOK:
            out.append((n, f"{n} doubles back ({t:.0f} degrees) at {[round(v) for v in at]}."))
        if not LineString(p).is_simple:
            out.append((n, f"{n} crosses itself."))
    ends = {n: r["pts"][-1] for n, r in rivers.items() if r["to"] == "sea"}
    for a in ends:
        for b in ends:
            if a < b and math.dist(ends[a], ends[b]) < 12:
                out.append((f"{a}|{b}", f"{a} and {b} reach the sea {math.dist(ends[a], ends[b]):.0f} units apart."))
    return out


def sharpest(p, span=8):
    cum = [0]
    for a, b in zip(p, p[1:]):
        cum.append(cum[-1] + math.dist(a, b))
    worst = (0, p[0])
    j = 0
    for i in range(len(p)):
        while j < i and cum[i] - cum[j + 1] >= span:
            j += 1
        if cum[i] - cum[j] < span:
            continue
        k = next((k for k in range(i, len(p)) if cum[k] - cum[i] >= span), None)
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
