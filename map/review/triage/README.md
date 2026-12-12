# Reviewing the AI checker's flags (December 2026)

The checking pass (`mapbuilder/verify.py`) flagged 698 problems in 477 records. `export.py` split them into
`set1-6.json`; reviewers checked each against the wiki archive following `BRIEF.md` and wrote `out1-6.json`
(verdict real / false_alarm / trivial, with the wiki's words and, for real ones, a checked fact and source).
`apply.py --write` turns real ones into pinned corrections (`map/summary_corrections.json`) and logs every verdict in
`map/review/log.json`; it is safe to run again.

State when this was saved: sets 1-5 complete; set 6 has 130 of its 152 problems judged.
So far 676 problems judged (see apply.py output for the split).

Still to do:
1. Finish set 6 (the 22 problems not yet in out6), then `python3 map/review/triage/apply.py --write`.
2. Rewrite records with new corrections, as half-price batches ("Summarise events" workflow: events, fights, places,
   seasons, town-summaries), then `python3 tests/summary_checks.py` (its corrections list should empty) and re-check
   the rewritten records with `verify` on a sample.
3. Close issues #15-27 (all but #17 read right after the rewrites; #17's fix is pinned) and #1, #3-11 (fixed and merged);
   report counts and money in #28.
