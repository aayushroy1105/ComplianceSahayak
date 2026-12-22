# Phase 10B Gazette reconciliation

## Source record and review levels

The [page inventory](PHASE_10B_PAGE_INVENTORY.json) records every original name,
SHA-256, authority and date discovery metadata, and every original page number.
All 41 originals match Phase 10's hashes. No new, missing, changed, or
byte-identical duplicate PDFs were found. It checks 196 nonempty page captures
against their inventories. 70 use embedded text and 126 use local OCR.
Discovery tags locate likely amendments and tables. They do not certify text
accuracy or identify the operative date of a particular legal provision.

The original 2011 Rule 6(2) starts on PDF page **46**, not page 45. The
2017 origin clause and conditional perishable-date clause both appear on PDF
page **10** of G.S.R. 629(E). The 2021 date modification is on PDF page **3**
of G.S.R. 779(E). These pages were rendered from the original PDFs and
visually checked. The principal Gazette excerpts in the preceding phase retain
their source-reference status.

## Provision coverage for the nine declaration fields

The [candidate catalogue](../../apps/backend/app/legal/gazette_review.json)
contains the exact excerpts, original filenames, page numbers, publication
and commencement dates, scope keys, known substitutions and review questions.
The prior [v2 catalogue](../../apps/backend/app/legal/gazette_review_v2.json)
retains its original bytes and version hash.

| Declaration | Candidate source and evidence | Legal review required |
| --- | --- | --- |
| Manufacturer | G.S.R. 202(E), Rule 6(1)(a), p. 42 and G.S.R. 456(E), electronic-party proviso, p. 2 | Verify role and address, food-law exceptions, and electronic QR conditions. A marketer address is insufficient to establish an importer. |
| Importer | G.S.R. 202(E), Rule 6(1)(a), p. 42 and G.S.R. 418(E), Rule 4 Explanation 2, p. 3 | Importer name/address and import scope require evidence. Confirm qualifying warehouse and stage. |
| Product name | G.S.R. 202(E), Rule 6(1)(b), p. 43 and G.S.R. 456(E), QR proviso, p. 2 | Verify generic name and whether QR printing and contents properly meet the exception. |
| Net quantity | G.S.R. 202(E), Rule 6(1)(c), p. 43 | Confirm measurement standards, units, package scope, and commodity schedules. Captured quantity does not prove measured quantity. |
| MRP | G.S.R. 202(E), opening of Rule 6(1)(e), p. 44 | Reconcile 2017 formatting, 2021 amendment and commencement chain, excise exceptions, and distinction from unit price. |
| Manufacture date | G.S.R. 202(E), Rule 6(1)(d), p. 43, G.S.R. 779(E), para 5(i), p. 3, and G.S.R. 722(E), warranty and electronics provisos, p. 4 | The candidate recognizes the 2024 transition. Establish commodity and warranty conditions, and any different law. |
| Expiry, best-before or use-by | G.S.R. 629(E), Rule 6(1)(da), p. 10 | Classify the printed date correctly and verify perishability and the other-law proviso. Other-law requirements are outside the present catalogue. |
| Country of origin | G.S.R. 629(E), Rule 6(1)(aa), p. 10 | Establish import scope and printed origin, manufacturing or assembly declaration. |
| Consumer care | G.S.R. 202(E), Rule 6(2), p. 46 and G.S.R. 456(E), p. 3 | Establish complaints contact details, electronic-product printed phone/email and QR alternatives. |

The [Phase 10 source coverage matrix](PHASE_10_COVERAGE.md) maps every supplied
instrument by source ID. It records the principal, early amendments,
corrigendum, commencement extensions, electronic QR changes, special product
rules, schedules, and guidance. In particular, G.S.R. 629(E) substituted
Chapter II scope and revised the food treatment under Rule 6(1)(a).
G.S.R. 779(E) omitted Rule 5 and altered Rule 6. Its intended commencement
then changed through successive notifications before 1 January 2024.
G.S.R. 722(E) separately starts its relevant date provisos on 1 April 2024.
G.S.R. 456(E) revised the earlier electronic QR provisos. G.S.R. 312(E)
substitutes the 2026 online country-of-origin requirement on 1 July 2027.
These are different amendment relationships. A later publication date alone
does not establish supersession.

## Decision and activation gate

The candidate evaluates evidence and unresolved scope separately. It skips
pre-commencement and superseded rows, excludes the import-specific retail
fields for a confirmed domestic product, and records citation, exact text and
observed OCR evidence on each remaining finding. No recognition result
establishes a violation. Pending is a workflow state before assessment.
The candidate returns Inconclusive because its coverage does not establish
all operative requirements and exemptions. An independent officer decision
still supports Compliant, Non-compliant and Inconclusive under the existing
workflow. It is a distinct record bound to the assessment and evidence.

Open questions include the full Chapter II exclusion chronology, current
definition and schedule text, complete food/cosmetics/drugs/excise
interactions, retailer/import stage and QR evidence, official bilingual text
and annexure verification, and commodity-specific legal thresholds. Qualified
review must reconcile them and supply a complete test matrix for definitive
outcomes. This is a review candidate, not a complete consolidated instrument.

For a future activation, freeze a reviewed immutable version, verify all
operative provisions and their boundary cases, exercise it on disposable
PostgreSQL, and take a consistent database/evidence backup with a restore drill.
Record the current version and open a maintenance window. Point the existing
activation command to the explicitly selected database only after approval.
Check readiness, assessment citations, officer decision binding, and retained
historical records before resuming writes. Rollback of rule content requires a
new immutable version. Gazette v3 was activated only in disposable state.
