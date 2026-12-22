# Phase 10D repository and preservation audit

## Git

Repository `/Users/aayushroy/Projects/ComplianceSahayak` stayed on `main`,
HEAD `e775e81756b037ad56c68145aa9e65aee1159f97`. Read Git with
`GIT_OPTIONAL_LOCKS=0`. Starting staged/unstaged binary diffs, porcelain
status, index entries and the raw index SHA-256 are in ignored
`.phase7/phase10d/`. Final raw index SHA-256 matches exactly
`070fa5671a3b7a33770df6281ce493b5eafa25e14ac0290be84e6b895b36c611`.
The index entries and staged diff match byte for byte.

Starting porcelain contained 681 entries, including 37 staged paths, 289
unstaged tracked paths and 387 untracked paths. Some paths were both
staged and unstaged. Final porcelain contained 695 entries, with 14 additions.
Verified all 387 starting untracked files, including
symlink targets, against the baseline SHA-256. Every original porcelain
entry remains. The only byte difference in the existing unstaged diff is
the Project Memory tool adding the Phase 10D decision and date to its
generated summary. The old working-tree changes in that summary remain.

No staging, unstaging, commit, push, branch switch, reset, stash or clean
occurred. The recovery copy was never entered. There were no production
source, dependency, migration, configuration or UI edits and no removals.
The 12 required artifacts, evaluator and test module are the only new
visible repository paths. Local source downloads, visual captures, logs
and screenshots are under ignored `.phase7/phase10d/`. The original
`Rules` directory and prior catalogue versions were only read.

## Operational preservation

Repeated live reads on port 8780 produced byte-identical before and after
snapshots for the officer identity, assigned dossier, authorized list,
current ruleset, audit and both original evidence SHA-256 hashes. Dossier
INS-20261129-2KEF8E retained declaration revision 1, evidence revision 2,
six audit events, pending adjudication and its unlocked status. The
active ruleset stayed `PCR evidence review 2026-11-27 v2`. These snapshots
verify the named dossier and exposed records. They are not a whole
database dump comparison.

The live service was not restarted, migrated, initialized, reseeded or
used for mutation tests. Upload, edit, assess, decision, lock, report and
map tests targeted disposable PostgreSQL and the isolated stack on port
18880. Candidate 10D has no runtime API, activation command or migration.
Existing activation serialization and historic version safeguards remain.
