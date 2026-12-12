"""A strict wiki update fails when a page download fails, and keeps the old snapshot (GitHub issue #3).

    python3 tests/scraper_strict.py     # exits non-zero on a failure

It runs the real pipeline (`scraper.run --strict`: discover, fetch, classify, render, index, verify) against a stub
wiki in a throwaway folder; nothing is sent to the live wiki and the real archive is never touched. A page is cached
and rendered at revision 10; the wiki then reports revision 11, and downloading it fails. The run must exit with an
error naming the page, the page must stay at revision 10, and the manifest's snapshot must not move on to the wiki's
newer edit. Once the download works again, the same run must succeed and the snapshot move on.
"""
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scraper import classify, common, discover, fetch, index, render, run, verify  # noqa: E402

MODULES = (common, classify, discover, fetch, index, render, run, verify)
PATHS = ("CACHE", "PAGE_CACHE", "DATA", "WIKI", "LOCAL")
OLD_SNAPSHOT, OLD_EDIT, NEW_EDIT = "2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z"
PAGE = {"pageid": 1, "ns": 0, "title": "Test page"}


class StubWiki:
    """Answers the few API calls the pipeline makes. `revid` is the page's latest revision; `broken` makes
    downloading the page fail, as the real client does once its retries run out."""
    revid, edited, broken, calls = 10, OLD_EDIT, False, []

    def __init__(self):
        pass

    def get(self, **params):
        StubWiki.calls.append(params)
        if params.get("list") == "allpages":
            pages = [PAGE] if params["apnamespace"] == 0 and params["apfilterredir"] == "nonredirects" else []
            return {"query": {"allpages": pages}}
        if params.get("meta") == "siteinfo":  # the wiki's clock, which always runs ahead of its last edit
            return {"query": {"general": {"sitename": "Stub wiki", "generator": "MediaWiki", "time": "2026-03-01T00:00:00Z"},
                              "statistics": {}}}
        if params.get("action") == "query" and params.get("rvprop") == "ids|timestamp":
            return {"query": {"pages": [{"pageid": 1, "revisions": [{"revid": StubWiki.revid, "timestamp": StubWiki.edited}]}]}}
        if params.get("action") == "parse":
            if StubWiki.broken:
                raise RuntimeError(f"giving up on {params}: http 503")
            return {"parse": {"text": f"<p>Revision {StubWiki.revid} of the test page.</p>", "wikitext": f"Revision {StubWiki.revid}",
                              "categories": [], "displaytitle": PAGE["title"], "revid": StubWiki.revid, "sections": []}}
        raise AssertionError(f"unexpected request {params}")

    def query_all(self, **params):
        yield self.get(action="query", **params)


def point_at(tmp: Path):
    """Every scraper module's folders, moved into tmp (render and index delete and rewrite whole folders)."""
    where = {"CACHE": tmp / ".cache", "PAGE_CACHE": tmp / ".cache" / "pages", "DATA": tmp / "data", "WIKI": tmp / "wiki",
             "LOCAL": tmp / "local-only"}
    for m in MODULES:
        for name in PATHS:
            if hasattr(m, name):
                setattr(m, name, where[name])
    run.Api = StubWiki
    for m in MODULES:  # never let a run near the real archive
        for name in PATHS:
            if hasattr(m, name) and tmp not in Path(getattr(m, name)).parents:
                raise SystemExit(f"refusing to run: {m.__name__}.{name} is {getattr(m, name)}")


def strict_run():
    """scraper.run --strict; returns (exit code, what it printed)."""
    out, argv = io.StringIO(), sys.argv
    sys.argv = ["scraper.run", "--strict"]
    code = 0
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            run.main()
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 1
        out.write(f"\n{e.code}\n")
    finally:
        sys.argv = argv
    return code, out.getvalue()


def main():
    problems = []
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t).resolve()
        point_at(tmp)
        # a page already cached and rendered at revision 10, with the snapshot of that time
        common.write_json(tmp / "data" / "manifest.json", {"site": "Stub wiki", "generator": "MediaWiki", "snapshot": OLD_SNAPSHOT,
                                                          "statistics": {}, "pages": [PAGE], "redirects": []}, indent=1)
        code, log = strict_run()
        cached = lambda: common.read_json(tmp / ".cache" / "pages" / "1.json.gz")["revid"]
        snapshot = lambda: common.read_json(tmp / "data" / "manifest.json")["snapshot"]
        rendered = lambda: "\n".join(p.read_text() for p in (tmp / "wiki").rglob("Test_page.md"))
        if code or cached() != 10 or "Revision 10" not in rendered():
            raise SystemExit(f"setting up revision 10 failed (exit {code}):\n{log}")
        # the wiki is edited (revision 11), and downloading the new revision fails
        StubWiki.revid, StubWiki.edited, StubWiki.broken = 11, NEW_EDIT, True
        code, log = strict_run()
        if code == 0:
            problems.append("a strict run succeeded although the page's new revision failed to download")
        if "Test page" not in log:
            problems.append("the failed run doesn't name the page that failed")
        if cached() != 10:
            problems.append(f"the cache holds revision {cached()}, not the last good revision 10")
        if snapshot() != OLD_SNAPSHOT:
            problems.append(f"the manifest snapshot moved to {snapshot()} although the page edited then wasn't downloaded")
        if "Revision 10" not in rendered():
            problems.append("the page's rendered text no longer shows revision 10")
        # the download works again: the same run catches up, succeeds, and the snapshot moves on
        StubWiki.broken = False
        code, log = strict_run()
        if code:
            problems.append(f"once the download worked, the strict run still failed:\n{log}")
        if cached() != 11 or "Revision 11" not in rendered():
            problems.append("once the download worked, the page wasn't brought up to revision 11")
        if snapshot() != NEW_EDIT:
            problems.append(f"once every page was downloaded, the snapshot is {snapshot()}, not the wiki's last edit {NEW_EDIT}")
        if any("profounddecisions" in json.dumps(c) for c in StubWiki.calls):
            problems.append("a request was meant for the live wiki")
    print("\n".join(problems) or "ok: a failed download fails a strict run and keeps the old snapshot; a later run catches up")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
