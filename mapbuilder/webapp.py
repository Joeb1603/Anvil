"""The atlas as an app on a phone's Home Screen: its icons, and the published copy that can be saved for offline use.

    python3 -m mapbuilder.webapp map _site    # what the "Publish atlas" workflow uploads
    python3 -m mapbuilder.webapp --icons      # redraw map/icons (needs Pillow; only after a change of shapes or colours)

The published copy is map/ plus two things worked out from the files themselves, so they can't fall behind them:
a version, written into index.html (`atlas-version`) and added to every file the page asks for, and offline.json, which
lists the files the installed app saves with a fingerprint of each. map/sw.js uses them to save only what changed, and
never to mix one version's files with another's.
"""
import hashlib
import json
import pathlib
import re
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAP_DIR = ROOT / "map"
STAMP = '<meta name="atlas-version" content="">'
FILES = ["battles.json", "fight_summaries.json", "place_summaries.json", "season_summaries.json", "town_summaries.json",
         "manifest.webmanifest"]  # with index.html, summaries/ and icons/: everything the page fetches


def fingerprint(blob):
    return hashlib.sha256(blob).hexdigest()


def publish(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    if out.exists():
        raise SystemExit(f"{out} is already there: give a new folder")
    shutil.copytree(src, out)
    page = (out / "index.html").read_text(encoding="utf-8")
    if page.count(STAMP) != 1:
        raise SystemExit("index.html has no place for its version: rebuild it with mapbuilder.build")
    names = FILES + sorted(f"{d}/{f.name}" for d in ("summaries", "icons") for f in (out / d).iterdir())
    files = {n: fingerprint((out / n).read_bytes()) for n in names}
    version = fingerprint(json.dumps([fingerprint(page.encode()), files], sort_keys=True).encode())[:12]
    (out / "index.html").write_text(page.replace(STAMP, STAMP.replace('""', f'"{version}"')), encoding="utf-8")
    files["index.html"] = fingerprint((out / "index.html").read_bytes())
    (out / "offline.json").write_text(json.dumps({"v": version, "files": files}, indent=0), encoding="utf-8")
    return version, files


def icons():
    """The Empire's lands in their nations' colours, from our own shapes."""
    from PIL import Image, ImageDraw
    css = (ROOT / "mapbuilder" / "template.html").read_text(encoding="utf-8")
    colour = lambda name: re.search(rf"--{name}: (#[0-9a-f]{{6}})", css)[1]
    data = json.loads((MAP_DIR / "data.json").read_text(encoding="utf-8"))
    land = [t for t in data["territories"] if not t["sea"]]
    slot = {h["id"]: h["slot"] for h in data["holders"]}
    home = [t for t in land if t["imperial"]]
    xs, ys = zip(*[p for t in home for poly in t["polys"] for p in poly])
    cx, cy, span = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(max(xs) - min(xs), max(ys) - min(ys))

    def draw(size, fill):
        """fill: how much of the icon the Empire spans."""
        n = size * 4
        k = n * fill / span
        im = Image.new("RGB", (n, n), "#16283f")
        d = ImageDraw.Draw(im)
        at = lambda poly: [((x - cx) * k + n / 2, (y - cy) * k + n / 2) for x, y in poly]
        for t in land:
            if not t["imperial"]:
                for poly in t["polys"]:
                    d.polygon(at(poly), fill="#2b405b")
        for t in home:
            for poly in t["polys"]:
                d.polygon(at(poly), fill=colour(slot.get(t["nation"], "emp")))
        for t in home:
            for poly in t["polys"]:
                p = at(poly)
                d.line(p + p[:2], fill="#101b2a", width=max(2, round(n / 170)), joint="curve")
        return im.resize((size, size), Image.LANCZOS)

    out = MAP_DIR / "icons"
    out.mkdir(exist_ok=True)
    for name, size, fill in (("icon-180", 180, .86), ("icon-192", 192, .86), ("icon-512", 512, .86), ("icon-mask-512", 512, .66), ("icon-32", 32, .96)):
        draw(size, fill).save(out / f"{name}.png", optimize=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--icons"]:
        icons()
    elif len(sys.argv) == 3:
        v, f = publish(*sys.argv[1:])
        print(f"version {v}: {len(f)} files saved for offline use")
    else:
        raise SystemExit(__doc__)
