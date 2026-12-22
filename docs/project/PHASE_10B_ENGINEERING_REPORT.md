# Phase 10B engineering report

## Acceptance status

**The phase remains open for complete legal consolidation and decision-grade
review.** Gazette v3 is a versioned evidence-review candidate with 21
page-cited provisions and observations across all nine declaration fields.
It does not yet consolidate every operative amendment and category exception.
It was activated and exercised on disposable PostgreSQL only.

- [Complete PDF and page inventory](../legal/PHASE_10B_PAGE_INVENTORY.json)
- [Field and source coverage, unresolved questions and activation gate](../legal/PHASE_10B_RECONCILIATION.md)
- [Candidate Gazette dataset](../../apps/backend/app/legal/gazette_review.json)
- [Real-photo diagnostic and independent collection checklist](../development/REAL_PACKAGE_OCR_ACCEPTANCE.md)
- [Repository file removal and retention inventory](PHASE_10B_REPOSITORY_AUDIT.md)
- [Architecture diagram](PHASE_10_CODEBASE_AUDIT.md#intended-architecture)

## Changes and findings

Every original was found and rehashed against the prior numbered page
captures. The page index checks 41 files and 196 captures. No missing,
changed or additional PDF was found. We visually checked the original
sources for the 2011 consumer-care clause, 2017 origin and conditional date
clauses, and 2021 manufacture-date amendment. The consumer-care citation
was corrected to page 46. Document capture and keyword indexing are distinct
from qualified legal reconciliation.

The candidate now cites principal retail observations for manufacturer,
product name, net quantity, MRP, manufacture date and consumer care, with
separate evidence review for importer, country of origin and conditional
date marking. It retains explicit unresolved questions for scope, QR and
exceptions. Its domestic exclusion and historical substitutions are exercised
in tests. Terminal system findings remain gated by source coverage and
evidence. Compliant and non-compliant product fixtures for the full legal set
cannot be certified from this partial candidate. Pending remains a workflow
state, and independent officer outcomes remain available.

The photographed foil crop exposed an unsupported Product Name emission from
tax/quantity boilerplate. A compact-tax check in the existing product-name
filter removed that emission on the same enhanced capture. All four visible
labels remained exact, and the other five fields were outside the frame.
The CER and WER comparison in the linked OCR report is diagnostic.
There are no new models or image transforms, and there is no independently
reviewed holdout covering the requested package categories.

Six unused frontend wrapper and type files were archived outside executable
source. No runtime service, public route, historical evaluator reference,
migration, or dependency was removed. The map and portal design were retained.

## Verification

| Check | Result |
| --- | --- |
| Backend integration on disposable PostgreSQL | 138 passed |
| Live OCR backend acceptance | 3 passed |
| PostgreSQL migration round trip and downgrade guard | Passed |
| Candidate legal regressions | 25 passed within backend suite |
| AI extraction and classification | 196 passed |
| OCR including model initialization and smoke | 185 passed |
| Frontend | 8 passed |
| Chrome Officer Portal | 6 passed |
| TypeScript and production build | Passed. Existing Vite chunk-size warning. |
| Actual India map against disposable stored locations | Passed at desktop and tablet sizes. Verified clusters, popup links, pan, zoom, filtering and refresh. |
| Gazette v3 full same-origin OCR-to-lock run | Passed after final extraction fix. Upload, extraction, evidence archive, audited correction, assessment, decision, acknowledgment, lock, report, and scoped evidence retrieval. |

The live demo was queried read-only. Its active version is
`PCR evidence review 2026-11-27 v2`. The named dossier detail, workflow and
audit responses were identical before and after, and both evidence SHA-256
hashes matched. The live stack was not restarted or upgraded in this phase.
The disposable stack was stopped. No database reset, reseed, migration or
candidate activation touched live state.

Git remained on main with identical HEAD and index hash. Starting and final
statuses and their diff are in the ignored `.phase7/phase10b/` directory.
Pre-existing work was preserved. No commit, push, stage or unstage occurred.

## Owner manual acceptance

1. Open http://127.0.0.1:8780 and sign in with the existing officer account.
   Open Map View at desktop and tablet widths. Confirm India is shown and the
   physical marker links to the correct dossier. Try the status filter.
2. Open INS-20261129-2KEF8E. Review the original images, OCR regions and raw
   values. Choose Edit Declarations and cancel unless you intend to update
   that existing record.
3. In a disposable demo, create an inspection using a synthetic label and
   optional test coordinates. Upload and run extraction. Check all nine
   fields and their provenance. Save a correction and verify the revision
   and audit event. Confirm that assessment requires an explicit click.
4. In the disposable database only, confirm the active version is Gazette
   v3 after the explicit test activation. Run assessment. Review quoted source,
   PDF page, observed evidence and unresolved scope. Enter an independent
   decision, provide a reason for disagreement, acknowledge a current
   inconclusive assessment if required, then lock.
5. Export the report, inspect system and officer outcomes, and verify OCR
   bytes and officer history. Confirm an unassigned officer cannot retrieve
   the dossier. Open the map and find the test record by its actual location.
6. Use the linked OCR checklist to collect blinded annotations and reserve a
   held-out set. Use the linked legal coverage matrix before planning qualified
   review or any live activation.
