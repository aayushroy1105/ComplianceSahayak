# Phase 8 officer workflow restoration

The existing demo is running with the restored workflow. Sign in and open `INS-20261129-2KEF8E`. The original dossier remains pending assessment, with declaration revision 1 and evidence revision 2.

## Reproduction and root causes

- The login endpoint issued a valid session but hand-built a user response without `officer_profile`. React used that response immediately. The dossier components required the profile ID to match the dossier's assigned officer ID. Chrome reproduced zero edit controls and zero assessment buttons just after login. Reloading fetched `/users/me` and revealed nine edit controls and the assessment action.
- The authenticated API confirmed that Demonstration Officer 1 has the same officer profile ID as the dossier assignment. The workflow returned `locked: false`, no current assessment, and no current decision. The role and assignment checks were working as designed.
- The header showed the extraction worker's `processing_status: COMPLETED` as a generic status. The right-hand card showed the independent `review_status: PENDING` and its only button depended on the missing profile. The header now says **Extraction: Complete**. The card shows the lock state, the next step, and direct links to declaration review, system assessment, and the officer decision.
- Leaflet attempted OpenStreetMap tile requests against the existing same-origin image policy. Chrome reproduced the blocked requests and grey canvas. The orange marker came from the dossier's recorded coordinates, approximately 30.35110, 76.36007.
- For the earphones, the classification signals `floor` and `model` produced a one-point tie. The old classifier picked Household by taxonomy order. A clear earphone/headphone/earbud/headset title now supplies affirmative electronics evidence. The older exact floor/model tie is corrected on read using the title. Ambiguous Household ties without product evidence return Unknown. Recorded OCR data and historical classifications remain intact.
- The manufacturer name shown on the dossier came from the declaration snapshot. The dashboard and history previously displayed only the registered manufacturer foreign key. List, detail, location, and new report responses now project the latest declaration and label its source as extracted and unconfirmed, officer entry, or registered. No manufacturer entity was created or merged.

## Implemented workflow

Login and session restoration use the same public user schema. The editor offers one atomic **Save Declarations** for the nine core fields and import applicability, as well as existing individual edits. Blank OCR fields accept text. Import applicability supports Yes, No, and Unknown. Inapplicable importer and origin inputs are hidden in the grouped editor. The retired packer field stays historical.

The backend checks authorization and the submitted declaration and evidence revisions under its existing mutation lock. An invalid grouped edit changes no fields. A successful grouped edit creates one revision, with old and new values and the actor recorded in audit. The original OCR text, bounding boxes and image references remain in the versioned snapshots. Corrections invalidate dependent assessments and decisions.

**Assess Compliance** and **Reassess Compliance** call the existing separate endpoints. The backend binds the result to the current revisions, active image manifest and legal ruleset. The UI shows available findings and legal references, identifies inputs that changed, and preserves the previous assessment and decision history. Current system findings remain separate from the officer decision.

Officers can choose Compliant, Non-compliant, or Inconclusive. Disagreement requires an existing predefined reason, with written explanation for Other. Locking requires a matching current assessment and officer decision. For an inconclusive assessment, the acknowledgment is bound to both IDs and recorded atomically with the lock. The advisory evaluator retains its existing partial coverage. Officer decisions and legal review remain independent.

Dashboard, history and analytics display separate system and officer metrics. Pending, stale, and legacy assessments are excluded from current outcome counts. Analytics reads successive API pages. Reports preserve the distinction and show historical decisions. Existing stored report files are preserved. The separately audited unlock-by-identifier operation retains its existing policy and does not grant dossier access.

## Map configuration

Default mode displays an offline explanation and a location list with genuine, validated coordinates and dossier links. Missing and out-of-range coordinates are excluded. Online mode uses Leaflet, fits visible markers, and supports panning, zoom, assessment colors, marker links, and OpenStreetMap attribution. A tile failure returns to the location list.

For a demo containing only synthetic locations, add `--online-map` before `start` or `restart` in the demo controller command. This sets the build's `VITE_MAP_TILE_URL` to the standard OpenStreetMap raster URL and permits only its tile host in the image policy. Leaving the flag off keeps the demo offline. The third party receives requested tile geometry and normal browser metadata. Dossier records, product names, and officer identities stay with the portal. Keep the offline default for private locations. OpenStreetMap's community service permits ordinary policy-compliant viewing and has limited capacity. Browser caching and attribution apply. [Tile usage policy](https://operations.osmfoundation.org/policies/tiles/)

## Verification

| Verification | Result |
| --- | --- |
| Backend suite on disposable PostgreSQL | 113 passed, including workflow, authorization, report, concurrency and grouped revision tests |
| Backend live AI/OCR acceptance | 3 passed |
| PostgreSQL migration drill | Round-trip and active-ruleset downgrade guard passed on disposable data |
| AI classification and extraction suite | 194 passed |
| PaddleOCR suite | 184 passed, including live model smoke |
| Frontend tests | 8 passed, including CSS external-directory build and coordinate validation |
| TypeScript and production build | Passed. Vite reported its large-chunk warning. |
| Chrome | 6 passed, including real post-login tablet locking and access boundaries on disposable data |
| Full same-origin demo smoke | Passed with live PaddleOCR, evidence upload and archive, manual correction, assessment, decision, acknowledgment, lock and stored report verification |
| Existing demo | All six health checks passed. Fresh Chrome login worked at 1440 and 1024 pixels. The second officer's dossier request returned 404. |
| Map desktop and tablet | Offline requested zero external tiles. The opt-in disposable demo returned HTTP 200 tiles and passed attribution, zoom and marker navigation checks. |

The existing dossier's workflow response, including its audit and revisions, matched before and after. Both evidence images matched by SHA-256. The only detail response differences were the intended display projections. The existing database, synthetic accounts, and evidence were used in place. No live initialization, reseed, data reset, historical record edit, schema migration, OCR model change, or legal rule change occurred. The disposable stack was stopped.

## Manual acceptance

1. Sign in as Demonstration Officer 1 and open `INS-20261129-2KEF8E` from Inspection Dossiers. Confirm **Extraction: Complete**, **Dossier unlocked**, and **Awaiting initial assessment**. Compare the evidence image and OCR overlays with the displayed declarations.
2. Select **Edit Declarations**. Fill or correct an applicable field after checking the photo. Use Cancel to verify the first draft is discarded. Re-enter a correction and choose **Save Declarations**. Check the new declaration revision and audit event. The assessment should remain pending.
3. Select **Assess Compliance**. Review the coverage, findings, legal links, declaration revision, evidence revision, and active ruleset. A partial assessment may be Inconclusive.
4. Record an independent final decision. When it differs, choose a reason. For Other, enter a written explanation. Confirm that the report and workflow show system and officer outcomes separately.
5. Before locking, change a declaration on a synthetic dossier. Verify that the assessment and decision move to history and **Reassess Compliance** appears. Click it, review the new findings, and record a new decision.
6. For an inconclusive system assessment, check the acknowledgment for the current assessment and decision, and select **Lock Docket**. Confirm that editing is disabled and the audit timeline records the acknowledgment and lock. Sign in as Officer 2 and confirm the first officer's dossier is outside that account's scope.
7. Create a second synthetic inspection with **New Inspection**. Add a synthetic package photo and choose **Create inspection and extract**. Repeat the review-to-lock flow. If the browser provides geolocation and you choose to share it with the local app, verify the recorded coordinates and dossier link in Map View. An inspection without coordinates should produce no marker.

## Files and Git safety

Backend changes cover the auth and workflow routes, public schemas, inspection list and location projections, workflow counts, report generation, and regression tests. Frontend changes cover API types, dossier and declaration pages, counts in dashboard/history/analytics, location rendering and tests. The AI classifier and its focused regression test handle the earphones case. The demo controller, proxy and runbook support optional online tiles.

The original checkout remains on `main` at `e775e81756b037ad56c68145aa9e65aee1159f97`. The index checksum matched. No commit, push, branch change, staging, reset or stash occurred. The recovery copy was untouched. The pre-existing restructuring status remains in the working tree. Exact starting and final status, file inventory, test logs, API snapshots and captures are stored in the ignored `.phase7/phase8/` directory.

- Dossier screenshots: `dossier-before.png`, `dossier-after-desktop.png`, `dossier-after-tablet.png`, and the expanded editor captures.
- Map screenshots: `map-before.png`, `map-after-desktop.png`, `map-after-tablet.png`, and the opt-in captures generated with synthetic data.
