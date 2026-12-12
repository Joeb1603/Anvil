# Reviewing the AI checker's flags (December 2026)

The checking pass (`mapbuilder/verify.py`) flagged 698 problems in 477 records. `export.py` split them into
`set1-6.json`; reviewers checked each against the wiki archive following `BRIEF.md` and wrote `out1-6.json`
(verdict real / false_alarm / trivial, with the wiki's words and, for real ones, a checked fact and source).
`apply.py --write` turns real ones into pinned corrections (`map/summary_corrections.json`) and logs every verdict in
`map/review/log.json`; it is safe to run again.

State: all 698 problems judged: 182 real (pinned), 146 false alarms, 370 trivial.


Done: records with corrections rewritten (events, fights, recaps, places, towns); report posted in #28.
