# ComplianceSahayak Phase 10C engineering report

**Release decision: candidate remains offline.** Source reconciliation and
the review inventory advanced. State/UT coverage, several central and sector
interpretations, decision-grade tests, qualified sign-off and independent OCR
validation remain open. The existing demo is available for officer workflow
demonstration using its existing legal version.

## Deliverables

| Area | Artifacts |
| --- | --- |
| Legal evidence | [Source register](../legal/PHASE_10C_SOURCE_REGISTER.json), [reconciliation](../legal/PHASE_10C_SOURCE_RECONCILIATION.md), [category and field coverage](../legal/PHASE_10C_CATEGORY_COVERAGE_MATRIX.md), [exemptions](../legal/PHASE_10C_EXEMPTION_REGISTER.md) |
| Legal candidate | [Obligation catalogue](../legal/PHASE_10C_OBLIGATION_CATALOGUE.json), [open questions](../legal/PHASE_10C_UNRESOLVED_QUESTIONS.md), [review and activation package](../legal/PHASE_10C_LEGAL_REVIEW_PACKAGE.md), [sign-off register](../legal/PHASE_10C_LEGAL_REVIEW_SIGNOFF.json) |
| OCR | [Dataset audit](../development/PHASE_10C_OCR_DATASET_AUDIT.md), [validation protocol](../development/PHASE_10C_OCR_VALIDATION_PROTOCOL.md), [results](../development/PHASE_10C_OCR_RESULTS.md), [collection plan](../development/PHASE_10C_OCR_DATA_COLLECTION_PLAN.md) |
| Engineering | [Test matrix](PHASE_10C_TEST_MATRIX.md), [repository audit](PHASE_10C_REPOSITORY_AUDIT.md), [offline preview](../../scripts/verification/review_legal_candidate.py), [candidate tests](../../apps/backend/tests/test_phase10c_candidate.py) |

## Legal coverage accounting

- 53 source records. Rehashed 41/41 supplied originals (196/196 numbered page
  captures). Identified 12 additional official instrument, guidance, draft or
  index records. Downloaded and hashed 6/12 new records, covering 308 pages.
  The total locally verified file inventory is 47 PDFs and 504 pages.
- 42 page-cited catalogue rows. 20 inherited page citations, 20 with Phase 10C
  visual checks and 2 checked against extracted text. A page check confirms
  an excerpt. It does not establish complete amendment history or legal effect.
- 41/42 rows record a commencement or inherited effective date. Two use a
  confirmed listing-event date for executable applicability. Other date
  bases, transitions or interactions need review. Section-level legal
  commencement is unresolved for the Jan Vishwas enforcement row.
- 19/42 rows map to at least one existing declaration field. All nine fields
  have source coverage for review. 23/42 have no direct field mapping and
  include conditions requiring separate documents, measurements or evidence.
  Some mapped rows also need evidence beyond a field value.
- 18 product and package groupings considered, including parallel sector
  obligations. 17 exemption and special-condition families indexed,
  zero approved for decision use. State/UT coverage remains 0/36 complete.
- Two dated listing applicability rows implemented and tested. Zero
  decision-grade provisions, zero approvals, 15 consolidated legal questions.
  A complete instrument-level amendment and corrigendum reconciliation
  remains unverified.

The new official readback includes the FSSAI milk-logo amendment
(commencement 1 July 2028), pan masala packaging and its parallel statutory
referral, Cosmetics Rule 34, the Jan Vishwas legal-metrology Schedule entry,
and DoCA guidance on imported label affixing and edible oils. The four 2026
PCR amendments in the supplied collection are tracked separately. The April
FSSAI draft has no operative role. The March FSSAI amendment and intervening
sector and state materials remain source or interpretation gaps.

## Implementation and evidence

Candidate `10C.1 c7b9cb876685` reads the immutable catalogue and
reports page, clause, original hash, source text, evidence requirement and
review states. The date preview uses the event date independently of the
inspection date. Confirmed domestic or out-of-scope listing facts can
exclude the relevant listing rule only. Missing scope, missing evidence
and superseded rows have distinct states. Parallel and unresolved rows
remain visible and the outcome is always `INCONCLUSIVE`.

The offline tool has no database or HTTP dependency. It has no activation
path. Historical v2/v3 assets and the default evaluator remain in the same
production path. The portal continues its existing nine-field workflow.
There were no backend route, frontend, OCR, schema, migration, dependency or
security-policy changes. No executable code was removed.

OCR scoring used saved recognizer outputs. Both configurations scored the
four readable blister-crop fields exactly, and both abstained for the five
out-of-frame fields with the current extractor. This is diagnostic only.
On 12 synthetic MRP contexts each recognizer with the current parser scored
7/7 exact positives and 5/5 expected abstentions. The independently
annotated holdout count is zero. No OCR model or extraction change was
justified by Phase 10C evidence.

## Test results

| Check | Result |
| --- | --- |
| Backend disposable PostgreSQL | 150 passed, including 12 new Phase 10C tests |
| Backend with disposable live AI | 3 additional acceptance executions passed |
| Database migration | Upgrade, downgrade, re-upgrade and activation-history downgrade guard passed |
| AI and extraction | 196 passed |
| OCR with real Paddle smoke enabled | 185 passed |
| Frontend unit and CSS build checks | 8 passed |
| TypeScript and production build | Passed. Existing Vite large-chunk warning. |
| Chrome workflow | 6 passed on fresh disposable PostgreSQL with same-origin build |
| India map | Desktop and tablet passed. Verified locations, clustering, dossier links, pan/zoom, filtering and refresh. |
| Synthetic end-to-end | Passed upload, OCR in 5.76 s, evidence archive, declaration edit, explicit assessment, independent decision, exact acknowledgment, lock, report, unauthorised access denial and stored evidence hashes. |

The initial OCR run skipped the opt-in Paddle smoke, then the full run
enabled it and passed. The first browser run had 5/6 passing. The login
response timed out because the test build did not use the demo same-origin
API setting. Rebuilding with `VITE_API_BASE_URL=/api/v1` corrected the
fixture without changing application code. All six passed on retry.
The final listed suites had zero failures and zero skips. The Phase 10C
candidate was not tested through activation or the UI because it remains
offline. Complete legal boundary tests and independent OCR metrics are
blocked. Online tile fetching was not revalidated. Desktop and tablet
screenshots are in the ignored local verification directory
(`india-popup-desktop.png` and `india-popup-tablet.png`).

## Live and Git preservation

The original checkout stayed on `main` at
`e775e81756b037ad56c68145aa9e65aee1159f97`. The starting porcelain
snapshot recorded 663 paths, including 37 staged, 289 with unstaged
tracked changes and 369 untracked. Some paths had both staged and
unstaged changes. The final snapshot has 681 paths and retains every
original status line. The only additions
to status are the Phase 10C artifacts, preview and test, and a project
memory issue record. No staging, unstaging, commit, push, branch switch,
reset or stash was performed. The index file byte hash changed during the
initial inspection. Its modification time coincided with a plain
`git status` invocation that can refresh cached file metadata. Staged
status entries stayed identical. No initial per-entry index hash was
captured, so the byte change cannot be independently attributed to
metadata alone. Exact status, index hashes and diff are in ignored
`.phase7/phase10c/`.

The live demo remained at `http://127.0.0.1:8780` using
`PCR evidence review 2026-11-27 v2`. The read-only snapshots were
byte-identical, including the signed-in officer profile, assigned dossier
detail, visible list, workflow, audit history and two image SHA-256 hashes.
Dossier INS-20261129-2KEF8E remained unlocked and pending, with declaration
revision 1, evidence revision 2, six audit events and no current assessment
or decision. The live stack was not restarted or upgraded. No database
write, init, reseed, migration or candidate activation was issued to live
state. The isolated stack on 18880 was stopped after verification. The
recovery copy was not accessed.

## Gates A–G

| Gate | Status |
| --- | --- |
| A · Source reconciliation | Partial. Verified supplied originals and six new PDFs. Unverified source records and full amendment coverage remain. |
| B · Categories and exemptions | Partial. Matrices exist. Central exclusions and sector/state interactions remain open. |
| C · Executable rule integrity | Scope-limited preview passed. Definitive compliance outcomes and exemptions remain blocked. |
| D · Qualified review | Review package prepared. Zero qualified sign-offs received. |
| E · Independent OCR | Blocked. Zero independently adjudicated holdout packages. |
| F · Operational safety | Verified for tested demo workflows and recorded live dossier snapshot. |
| G · Release | Existing demo can demonstrate the workflow. No-go for candidate activation or production legal use. |

## Owner acceptance

1. Open [the local Officer Portal](http://127.0.0.1:8780). Sign in as the
   existing assigned officer. Open INS-20261129-2KEF8E and check the two
   evidence images, nine declarations, pending assessment and six audit
   events. Cancel any edit to keep the live preservation baseline intact.
2. Open Map View at desktop and tablet widths. Select a recorded location,
   inspect the popup and follow its dossier link. Test zoom, pan and filter.
3. On a disposable demo only, create an assigned dossier. Upload the
   synthetic fixture. Run extraction, check source regions, edit one
   declaration, and confirm the edit creates a revision without
   assessing automatically.
4. Explicitly assess, examine citations and evidence, and record an
   independent decision with a reason where required. If inconclusive,
   acknowledge the exact current assessment before lock. Export the report
   and verify stored evidence and history. Check access from another officer.
5. Preview a synthetic dated listing from the repository root. The result
   should include the initial listing clause and mark its evidence missing.

   ```sh
   python3 scripts/verification/review_legal_candidate.py /dev/stdin <<'JSON'
   {"facts":{"ecommerce_entity":true,"imported":true,"selling":true},"dates":{"listing_event":"2026-11-29"},"evidence":{}}
   JSON
   ```

6. Before an activation proposal, finish source and scope review,
   complete decision-grade tests, obtain qualified review, and run the
   disposable migration and activation rehearsal. Collect and adjudicate
   the independent OCR holdout before making production-accuracy claims.
