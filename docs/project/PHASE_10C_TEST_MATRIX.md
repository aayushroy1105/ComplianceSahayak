# Phase 10C test matrix

**Preview** means an automated scope, date or evidence check. **Regression**
means an existing operational check. **Blocked** means no decision-grade
expected result can be asserted from the available legal review.

| Case | Coverage and expected result |
| --- | --- |
| Ordinary retail and verified violations | Existing assessment and lock regression passed. Complete legal positives and negatives blocked by consolidated scope and full evidence. |
| Product-specific additional obligation | E-commerce preview requires dated listing and filter evidence. Cosmetics warnings, device marks and milk logo are source-review only. |
| Partial exemption | Food clause, QR, cosmetic batch/ingredient/quantity and package hierarchy recorded independently. No runtime exemption suppression. |
| Complete exemption | Blocked pending authoritative facts and scope. No blanket exemption state in preview. |
| Small package boundaries | Blocked. Test thresholds and commodity carve-outs in the exemption register. |
| Agricultural threshold boundaries | Blocked at 25 and 50 kg and intermediate values until Rule 3 overlap is reconciled. |
| Institution and industrial consumers | Blocked without purchaser, sale, permitted seller and use evidence. |
| Export | Blocked pending actual destination and domestic re-entry evidence. |
| Imported / domestic | Preview asserts confirmed domestic exclusion, unknown remains unresolved, and imported listing needs evidence. |
| Group, multiple or assorted units | Blocked pending verified definitions and package hierarchy. |
| Food small surface or outer package | Blocked pending complete FSSAI legal text and panel evidence. |
| Drug and DPCO treatment | Blocked pending formulation classification and latest applicable DPCO text. |
| Alcohol and state/UT variations | Blocked for all 36 jurisdictions. |
| Parallel laws or unresolved conflict | Preview preserves independent food, cosmetics, pan masala and DPCO rows when listing is excluded. Outcome remains inconclusive. |
| Uncertain classification or import | Unknown and malformed import assertions stay unresolved. Other categories are review-only. |
| Missing, unreadable or incomplete evidence | Listing missing evidence tested. Package OCR workflow regression passed. Unreadable images cannot support legal absence. |
| Future and historical amendments | Preview covers before/at 1 July 2026 and before/at 1 July 2027. Milk logo commencement source verified. Lot transition tests blocked. |
| Superseded version | Preview reports original listing row superseded at 1 July 2027 and preserves its citation. |
| Partial legal status | Preview always returns inconclusive and preserves source page, hash and evidence references. |
| Provenance and review status | Catalogue tests verify source and obligation link integrity, baseline hash, candidate version, supersession boundary and empty sign-off. |

## Operational regressions

- Full backend tests exercise role boundaries, assigned officer, evidence
  and declaration invalidation, ruleset concurrency, independent decision,
  disagreement, legacy lock, unlock and audit history.
- Live-service backend mode adds three acceptance checks against the
  disposable AI endpoint.
- Migration tests exercise downgrade, upgrade and prior activation history
  protection. Phase 10C has no schema or activation change.
- Synthetic proxy smoke checks upload, OCR, archived images, audited
  declaration revision, explicit assessment, decision, acknowledgment,
  locking, report, scoped file retrieval and evidence digest.
- Chrome uses real officer sessions at tablet width. Separate offline India
  map checks cover data from stored synthetic locations on desktop and tablet.
- The Phase 10C preview is not a portal feature. UI and DB activation
  tests for this incomplete candidate are out of the testable scope.

See the [engineering report](PHASE_10C_ENGINEERING_REPORT.md) for exact results.
