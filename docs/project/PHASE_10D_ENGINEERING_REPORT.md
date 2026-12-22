# ComplianceSahayak Phase 10D engineering closeout

**A. Engineering completion:** The bounded candidate is complete for the
five executable clauses and their evidence checks. The comprehensive
rulebook is incomplete. Primary attachment gaps, effective-dated
consolidation and State/UT coverage remain open. The ledger preserves
the exact extent of review so the existing system can be maintained and
qualified reviewers can work from an auditable baseline.

**B. Operational legal readiness:** **No-go.** No rule is approved for a
real compliance decision. No activation was attempted. The existing
demo continues its same officer workflow on its existing ruleset.

## Deliverables

- [Source-to-rule ledger](../legal/PHASE_10D_SOURCE_TO_RULE_LEDGER.json)
  and [source reconciliation](../legal/PHASE_10D_SOURCE_RECONCILIATION.md)
  contain source dispositions, hashes, page navigation and amendment links.
- [Category and State/UT matrix](../legal/PHASE_10D_CATEGORY_COVERAGE_MATRIX.md)
  and [exemption register](../legal/PHASE_10D_EXEMPTION_REGISTER.md)
  record product, evidence and jurisdictional scope.
- [Obligation catalogue](../legal/PHASE_10D_OBLIGATION_CATALOGUE.json),
  [offline evaluator](../../scripts/verification/review_phase10d_rulebook.py)
  and [tests](../../apps/backend/tests/test_phase10d_rulebook.py) bind
  rule decisions to the immutable catalogue and ledger.
- [Unresolved questions](../legal/PHASE_10D_UNRESOLVED_QUESTIONS.md),
  [review package](../legal/PHASE_10D_LEGAL_REVIEW_PACKAGE.md) and
  [sign-off](../legal/PHASE_10D_LEGAL_REVIEW_SIGNOFF.json) record
  dependencies and approval status.
- [Test matrix](PHASE_10D_TEST_MATRIX.md), [OCR status](../development/PHASE_10D_OCR_FINAL_STATUS.md)
  and [preservation audit](PHASE_10D_REPOSITORY_PRESERVATION_AUDIT.md)
  record verification on existing operational paths.

## Closure accounting

| Unit | Result |
| --- | --- |
| Source register | 53/53 inherited records resolved to local bytes, including the six inherited gaps. 68 total records after 15 additions. |
| Sources by material | 59 locally hashed PDFs with 1,994 page positions, seven hashed HTML indexes, two additional primary PDFs unresolved. One page has no text capture. |
| Inherited catalogue audit | 42/42 normalized excerpts matched the cited page. All stable IDs retained. Reconciled the Jan Vishwas commencement and enriched scope/evidence without changing historic catalogue bytes. |
| Ledger rows | 139, including 98 with source page, clause and excerpt, and 41 original rule/schedule heading rows. A row can group several provisions. |
| Candidate obligations | 77, including 35 additions and zero removals relative to 10C. 42 inherited IDs audited and carried forward. |
| Amendment reconciliation | Six bounded rows have a checked specific change/date relationship. 133 ledger rows retain broader reconciliation gaps. This count does not represent complete instrument histories. |
| Applicability and exemptions | Five bounded applicability clauses tested. Three are narrow exemptions. 17 inherited exemption families have explicit dispositions. Zero fully reconciled nationwide. |
| Executable rules | Five implemented and tested on dated, referenced fixture facts. 72 candidate obligations are source-review only. |
| Qualification and unresolved scope | All 77 obligations await qualified review. Zero approved. 14 grouped outstanding questions. Complete State/UT coverage is 0/36. |

The most consequential corrections were the **1 May 2026** Jan Vishwas
entry 66 start, the **1 July 2027** start for the FSSAI March amendment,
and replacement of the original medical-device UDI date by an appointed
date mechanism. The source ledger preserves a later device date as
unresolved until the applicable order is verified. The NPPA amendment
and state source are now locally inspectable. The statutory authority,
effective date, affected clauses and evidence still need product-specific
review. The [reconciliation](../legal/PHASE_10D_SOURCE_RECONCILIATION.md)
states the exact two additional source gaps and the remaining scope limits.

## Design and scope changes

Candidate version `10D.1 4a6423c2d3ac` has a SHA-256 binding to the
source ledger. It evaluates two versions of the imported online-listing
rule, two cosmetic thresholds and the FSSAI infant-nutrition relief.
Evidence records must carry a reference. Conflicts, unknown facts,
absence of direct evidence, supersession and pre-commencement have
distinct states. Positive or negative listing evidence affects only that
clause. Partial exceptions do not erase unrelated requirements.

The tool runs in the verification layer using the existing versioned
catalogue convention. It has no access to production data. The existing
activatable legal engine, historical versions and officer UI are in
their original runtime paths. Global outcome stays `INCONCLUSIVE`
because neither complete applicable coverage nor legal approval is
established. No OCR change or broad cleanup was needed.

Created the 12 named report artifacts and the evaluator and test module.
Project Memory updated its generated summary with the decision. No
runtime, OCR, schema, migration, frontend or authorization files were
modified. No executable code or historical data was removed.

## Regression results

| Check | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: |
| Backend on disposable PostgreSQL, including 31 new candidate cases | 181 | 0 | 0 |
| Backend with disposable live AI | 3 | 0 | 0 |
| AI and extraction | 196 | 0 | 0 |
| OCR including opt-in Paddle smoke | 185 | 0 | 0 |
| Frontend, including CSS build | 8 | 0 | 0 |
| Chrome workflow with real disposable officer sessions | 6 | 0 | 0 |

TypeScript and the production build passed. Vite retained its existing
large-bundle warning. PostgreSQL migration round trip and activation-history
downgrade guard passed. Existing concurrency tests exercised ruleset
version and lock protection. Phase 10D itself has no DB migration or
activation path, so candidate DB activation was inapplicable.

The disposable stack passed upload, real OCR, archived evidence,
declaration correction, explicit assessment, independent decision,
acknowledgment, lock, report, authorization and evidence hash checks.
Upload-to-OCR took 6.23 seconds in the smoke run. India map passed
desktop and tablet checks for stored locations, clustering, popup dossier
links, zoom, pan, filters and refresh with offline geography.
Online tile access was outside this regression run. State-level legal
decisions, legally complete exemptions and OCR field performance on
an independent holdout were not validated.

## Preservation and owner acceptance

The live before and after snapshots match byte for byte. The live ruleset
and two evidence hashes are unchanged. The disposable service was stopped.
Git remains on `main` at `e775e81756b037ad56c68145aa9e65aee1159f97`.
The raw index fingerprint, index entries and staged diff match. No
staging, unstaging, commit, or push occurred. Existing changes and
untracked user content were preserved. Only the generated project memory
summary changed among pre-existing visible file paths.

1. Open [Officer Portal](http://127.0.0.1:8780) with the existing assigned
   account. View INS-20261129-2KEF8E, its two evidence images, pending
   assessment, declarations and audit events. Cancel edits to retain the
   verified baseline.
2. On disposable state, create a dossier and synthetic location. Upload
   the package fixture, extract, revise one declaration, assess explicitly,
   record an independent decision and acknowledge the current inconclusive
   assessment before locking. Export and check the report, audit and evidence.
3. Check the stored location on the India map. Confirm that another officer
   cannot access the dossier or its evidence.
4. For qualified review, use the version-matched ledger, candidate,
   legal review package and the 31 fixture cases. Record only actual
   signed decisions in the review register. Independent OCR evidence
   remains a separate gate.
