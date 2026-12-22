# Real-world dataset specification

Keep the dataset in a private access-controlled directory with its manifest, original image files, original annotation artifacts and adjudication artifacts. Use the existing `compliancesahayak-independent-ocr-manifest/v1` shape and the Phase 11 metadata below. Preserve originals in write-restricted storage. Store consent evidence and any mapping back to people or commercial records separately with custodian-only access.

| Record | Required values |
| --- | --- |
| Package | `id`, `product_id`, `packaging_id`, `design_group`, split, capture kind, permission record, image map and panel completeness |
| Image | Unique `sample_id`, relative file path, SHA-256, capture date, surface, angle in [0, 360), visibility |
| Image visibility | `READABLE`, `PARTIAL`, `UNREADABLE` |
| Permission | Opaque consent reference, evaluation and aggregate-export permission, inclusive validity interval, separate verified custodian for real captures |
| Holdout review | Two independent blind annotator records with pinned original artifacts, distinct adjudicator, pinned adjudication artifact, field decisions and readable reference transcripts by surface |
| Prediction | Separate pinned JSON covering exactly the holdout package IDs, original image SHA-256 by panel, extracted fields, panel transcripts and model/configuration digest |

Opaque IDs use 12 lowercase hexadecimal characters with prefixes `pkg-`, `prd-`, `pac-`, `grp-`, `img-`, `perm-` and `rev-` as appropriate. Declare `PERMISSIONED_REAL` or `SYNTHETIC_FIXTURE`. Keep a design group within one of `training`, `validation` or `holdout`. Put near-duplicate packaging designs in one group through custodian review. The tool checks group IDs and exact duplicate bytes. Group classification remains a human responsibility.

Use ISO calendar dates. Tie permission to each capture and confirm its continued validity at evaluation. The custodian verifies authority, identity, scope, consent and retention outside the tool. The tool checks the manifest declarations, referenced file bytes and integrity pins. Keep confidential text, product names and image bytes out of published exports. Review aggregate exports for disclosure risk before sharing, particularly with small cohorts.

From `services/ai-ocr/ai`, using its project Python environment:

```sh
python -m tools.pilot_dataset "$MANIFEST" --manifest-sha256 "$MANIFEST_SHA256"
python -m tools.pilot_dataset "$MANIFEST" --manifest-sha256 "$MANIFEST_SHA256" \
  --predictions "$PREDICTIONS" --predictions-sha256 "$PREDICTIONS_SHA256"
```

Read the expected digests from the custodian's freeze record. `--fixture` selects synthetic scoring. A mixed real and synthetic holdout is rejected for scoring. See the [fixture-based contract checks](../../../services/ai-ocr/ai/tests/test_pilot_dataset.py).
