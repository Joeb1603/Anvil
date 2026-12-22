"""Checks the nation colours in mapbuilder/template.html stay distinct, in all four sets (normal and
colour-blind mode, each light and dark), for normal vision and simulated colour blindness.

    python3 tests/colours.py        # prints the numbers; exits 1 if any set falls below its floor

Distances are OKLab x 100 (about 10 = clearly different). Colour blindness is simulated with the Machado
et al. (2009) matrices for deuteranopia, protanopia and tritanopia at full strength. Neighbours are pairs of
Imperial nations that border each other in any season (from map/data.json)."""
import itertools, json, re, sys
from pathlib import Path
import numpy as np
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[1]
M = {'deutan': [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]],
     'protan': [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
     'tritan': [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]]}
KEY = {'dawn': 'Dawn', 'highguard': 'Highguard', 'orcs': 'Imperial Orcs', 'navarr': 'Navarr', 'brass': 'The Brass Coast',
       'league': 'The League', 'marches': 'The Marches', 'urizen': 'Urizen', 'varushka': 'Varushka', 'wintermark': 'Wintermark'}
# floors: (neighbours, normal vision), (neighbours, any colour blindness), (any two nations, any colour blindness)
FLOORS = {'normal light': (14, 8.5, 0), 'normal dark': (12, 8, 0), 'colour-blind light': (13, 8, 8), 'colour-blind dark': (11, 7, 7)}


def lin(c): c = c / 255; return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
def unlin(c): c = np.clip(c, 0, 1); return np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055) * 255
def rgb(h): return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float)
def oklab(c):
    r, g, b = lin(c)
    l, m, s = ((0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3), (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3),
               (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3))
    return np.array([0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s, 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
                     0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s])
def dE(a, b, k=None):
    f = (lambda c: unlin(np.array(M[k]) @ lin(c))) if k else (lambda c: c)
    return 100 * float(np.linalg.norm(oklab(f(rgb(a))) - oklab(f(rgb(b)))))


def palettes():
    css = (ROOT / 'mapbuilder' / 'template.html').read_text()
    blocks = {'normal light': re.search(r'^:root \{(.*?)\}', css, re.S | re.M).group(1),
              'normal dark': re.search(r':root\[data-theme="dark"\] \{(.*?)\}', css, re.S).group(1),
              'colour-blind light': re.search(r':root\[data-cb\] \{(.*?)\}', css, re.S).group(1),
              'colour-blind dark': re.search(r':root\[data-cb\]\[data-theme="dark"\] \{(.*?)\}', css, re.S).group(1)}
    out = {}
    for name, b in blocks.items():
        pal = {KEY[k]: v for k, v in re.findall(r'--(\w+): (#[0-9a-fA-F]{6});', b) if k in KEY}
        if len(pal) != len(KEY):
            sys.exit(f'{name}: found {len(pal)} of {len(KEY)} nation colours')
        out[name] = pal
    return out


def auto_dark():
    """The dark colours are written twice: for the Theme button's Dark, and for a dark device with the theme on Auto.
    Both must hold the same colours, and every colour must sit inside a rule (a browser drops a rule with a colour
    outside its braces, and says nothing)."""
    css = re.search(r'<style>(.*?)</style>', (ROOT / 'mapbuilder' / 'template.html').read_text(), re.S).group(1)
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    bad, depth, at = [], 0, ''
    for part in re.split(r'([{}])', css):
        if part == '{': depth += 1; at = (at + ' ' + last.strip())[-200:] if depth > 1 else last.strip()
        elif part == '}': depth -= 1
        elif re.search(r'--[\w-]+:', part) and (depth == 0 or (depth == 1 and at.startswith('@'))):
            bad.append(f'a colour outside any rule: {part.strip()[:80]}')
        last = part
    cols = lambda b: dict(re.findall(r'--([\w-]+): ([^;]+);', b))
    for what, auto, dark in (('normal', r':root:not\(\[data-theme="light"\]\) \{(.*?)\}', r':root\[data-theme="dark"\] \{(.*?)\}'),
                             ('colour-blind', r':root\[data-cb\]:not\(\[data-theme="light"\]\) \{(.*?)\}', r':root\[data-cb\]\[data-theme="dark"\] \{(.*?)\}')):
        a, b = cols(re.search(auto, css, re.S).group(1)), cols(re.search(dark, css, re.S).group(1))
        bad += [f'{what} dark: --{k} is {a.get(k)} on a dark device but {b.get(k)} with Theme set to Dark' for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
    return bad


def neighbours(powers=None):
    d = json.loads((ROOT / 'map' / 'data.json').read_text())
    imp = powers or {h['id'] for h in d['holders'] if h['group'] == 'Imperial nations' and h['id'] in KEY.values()}
    tl = d['control']['timeline']
    def holder(t, r, s):
        h = None
        for i, x in (tl.get(t, {}).get(r) or tl.get(t, {}).get('') or []):
            if i <= s: h = x
        return h
    cells = [(t['name'], r['name'], Polygon(r['polys'][0]).buffer(1.5)) for t in d['territories'] if not t.get('sea')
             for r in t['regions'] if r['polys'] and len(r['polys'][0]) > 2]
    adj = [(a, b) for a, b in itertools.combinations(cells, 2) if a[2].intersects(b[2])]
    pairs = set()
    for s in range(len(d['seasons'])):
        for a, b in adj:
            ha, hb = holder(a[0], a[1], s), holder(b[0], b[1], s)
            if ha != hb and ha in imp and hb in imp:
                pairs.add(tuple(sorted((ha, hb))))
    return sorted(pairs)


def r_ok(t): return not t.get('sea')


def main():
    nb, bad = neighbours(), auto_dark()
    for name, pal in palettes().items():
        n1 = min((dE(pal[a], pal[b]), a, b) for a, b in nb)
        n2 = min((dE(pal[a], pal[b], k), a, b, k) for a, b in nb for k in M)
        n3 = min((dE(pal[a], pal[b], k), a, b, k) for a, b in itertools.combinations(pal, 2) for k in M)
        f = FLOORS[name]
        print(f'{name:19} neighbours {n1[0]:5.1f} ({n1[1]}/{n1[2]})  colour-blind neighbours {n2[0]:5.1f} ({n2[1]}/{n2[2]}, {n2[3]})'
              f'  colour-blind any pair {n3[0]:5.1f} ({n3[1]}/{n3[2]}, {n3[3]})')
        for v, fl, what in ((n1[0], f[0], 'neighbours'), (n2[0], f[1], 'colour-blind neighbours'), (n3[0], f[2], 'colour-blind any pair')):
            if v < fl: bad.append(f'{name}: {what} {v:.1f} is below {fl}')
    # the vallorn (sickly green, inside Navarr's forests) must stay apart from everything it borders
    css = (ROOT / 'mapbuilder' / 'template.html').read_text()
    for name, pal in palettes().items():
        blk = {'normal light': r'^:root \{(.*?)\}', 'normal dark': r':root\[data-theme="dark"\] \{(.*?)\}',
               'colour-blind light': r':root\[data-cb\] \{(.*?)\}', 'colour-blind dark': r':root\[data-cb\]\[data-theme="dark"\] \{(.*?)\}'}[name]
        v = re.search(r'--vallorn: (#[0-9a-fA-F]{6});', re.search(blk, css, re.S | re.M).group(1)).group(1)
        near = ['Navarr', 'The Marches', 'Imperial Orcs', 'Dawn', 'Highguard']
        w = min((dE(v, pal[n], k), n, k or 'normal') for n in near for k in [None, *M])
        print(f'{name:19} vallorn {v}: closest {w[0]:5.1f} ({w[1]}, {w[2]})')
        if w[0] < 7: bad.append(f'{name}: vallorn {w[0]:.1f} from {w[1]} ({w[2]}) is below 7')
    # every power that borders another: Imperial nations, barbarians, the vallorn (hatched powers included)
    BKEY = {'Jotun': 'jotun', 'Thule': 'thule', 'Grendel': 'grendel', 'Druj': 'druj', 'Vallorn': 'vallorn'}
    blkre = {'normal light': r'^:root \{(.*?)\}', 'normal dark': r':root\[data-theme="dark"\] \{(.*?)\}',
             'colour-blind light': r':root\[data-cb\] \{(.*?)\}', 'colour-blind dark': r':root\[data-cb\]\[data-theme="dark"\] \{(.*?)\}'}
    allnb = neighbours(set(KEY.values()) | set(BKEY))
    for name, pal in palettes().items():
        v = dict(re.findall(r'--(\w+): (#[0-9a-fA-F]{6});', re.search(blkre['normal light' if name == 'colour-blind light' else 'normal dark' if name == 'colour-blind dark' else name], css, re.S | re.M).group(1)))
        v.update(dict(re.findall(r'--(\w+): (#[0-9a-fA-F]{6});', re.search(blkre[name], css, re.S | re.M).group(1))))
        full = dict(pal, **{n: v[k] for n, k in BKEY.items()})
        w = min((dE(full[a], full[b], k), a, b, k or 'normal') for a, b in allnb if a in BKEY or b in BKEY for k in [None, *M])
        print(f'{name:19} barbarians and vallorn vs their neighbours: closest {w[0]:5.1f} ({w[1]}/{w[2]}, {w[3]})')
        if w[0] < 5.5: bad.append(f'{name}: {w[1]}/{w[2]} {w[0]:.1f} ({w[3]}) is below 5.5')
    # the map itself: the seas, what lies beyond the wiki's map, and uncontrolled land (a shade of the beyond),
    # each against the powers that really touch it in some season
    d = json.loads((ROOT / 'map' / 'data.json').read_text())
    tl = d['control']['timeline']
    def held(t, r):
        out = set()
        for i, x in (tl.get(t, {}).get(r) or tl.get(t, {}).get('') or []): out.add(x)
        return out
    shapes = [(t, r['name'], Polygon(r['polys'][0]).buffer(1.5)) for t in d['territories'] if r_ok(t) for r in t['regions'] if r['polys'] and len(r['polys'][0]) > 2]
    seas = [Polygon(p).buffer(1.5) for t in d['territories'] if t.get('sea') for p in t['polys'] if len(p) > 2]
    touch = {'sea': set(), 'free': set()}
    for t, r, g in shapes:
        hs = held(t['name'], r)
        if any(g.intersects(x) for x in seas): touch['sea'] |= hs - {'Uncontrolled'}
        if 'Uncontrolled' in hs:
            for t2, r2, g2 in shapes:
                if g2 is not g and g.intersects(g2): touch['free'] |= held(t2['name'], r2) - {'Uncontrolled'}
    # the lands beyond the Empire (map/world.json, traced from a community map) against what they touch
    wl = json.loads((ROOT / 'map' / 'world.json').read_text()).get('lands', []) if (ROOT / 'map' / 'world.json').exists() else []
    touch['far'] = set()
    if wl:
        from shapely.ops import unary_union
        L = unary_union([Polygon(p).buffer(0) for p in wl if len(p) > 2]).buffer(3)
        for t, r, g in shapes:
            if g.intersects(L): touch['far'] |= held(t['name'], r) - {'Uncontrolled'}
    for name in palettes():
        blk = re.search(blkre['normal light' if 'light' in name else 'normal dark'], css, re.S | re.M).group(1)
        v = dict(re.findall(r'--(\w+): (#[0-9a-fA-F]{6});', blk))
        v.update(dict(re.findall(r'--(\w+): (#[0-9a-fA-F]{6});', re.search(blkre[name], css, re.S | re.M).group(1))))
        pal = dict(palettes()[name], **{n: v[k] for n, k in BKEY.items() if k in v})
        w = min((dE(v[a], v[b], k), a, b, k or 'normal') for a, b in [('free', 'sea'), ('far', 'sea'), ('far', 'free')] for k in [None, *M])  # not against the background (void): the square fades into it on purpose
        w2 = min((dE(v[x], pal[n], k), x, n, k or 'normal') for x in touch for n in touch[x] if n in pal for k in [None, *M])
        print(f'{name:19} sea, beyond the map, unknown land: closest {w[0]:5.1f} ({w[1]}/{w[2]}, {w[3]}); against what they touch {w2[0]:5.1f} ({w2[1]}/{w2[2]}, {w2[3]})')
        if w[0] < 5.5 or w2[0] < 5.5: bad.append(f'{name}: map background colours too close ({w[0]:.1f}, {w2[0]:.1f})')
    print(f'{len(nb)} neighbouring Imperial pairs, {len(allnb)} neighbouring pairs in all checked')
    if bad:
        print('\n'.join('FAIL ' + b for b in bad)); sys.exit(1)


if __name__ == '__main__':
    main()
