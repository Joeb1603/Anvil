"""Run the whole pipeline:  python3 -m scraper.run [--skip-fetch] [--strict]

--strict exits with an error if a page is missing from the output, or if a new or edited page failed to download
(its older revision would be published as if current), for unattended runs."""
from __future__ import annotations

import sys

from .classify import classify_all
from .common import Api
from .discover import discover
from .fetch import fetch
from .index import build_indexes
from .render import render_all
from .verify import verify


def main() -> None:
    failures = []
    if "--skip-fetch" not in sys.argv:
        api = Api()
        print("discover:", {k: len(v) for k, v in discover(api).items() if isinstance(v, list)})
        failures = fetch(api)
        print("fetch failures:", len(failures))
    print("classified:", len(classify_all()))
    print("render:", render_all())
    print("index:", build_indexes())
    report = verify()
    print("verify:", {k: (len(v) if isinstance(v, list) else v) for k, v in report.items()})
    if "--strict" in sys.argv and (report["missing_output_files"] or report["duplicate_paths"]):
        sys.exit("verify failed: pages missing from the output or written twice")
    if "--strict" in sys.argv and failures:
        sys.exit(f"fetch failed: {len(failures)} new or edited page(s) not downloaded, so the archive still has their older "
                 f"revisions: " + ", ".join(f["title"] for f in failures[:20]) + (" ..." if len(failures) > 20 else ""))


if __name__ == "__main__":
    main()
