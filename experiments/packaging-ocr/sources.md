# Packaging image sources

| Source | Status | Licence evidence |
| --- | --- | --- |
| Open Food Facts | Two original side-panel photos acquired through official search, product and image endpoints. Candidate access only. | Contributors license their photos under CC BY-SA 3.0. The terms distinguish the photographs from artwork, likenesses, trademarks and other depicted rights. |
| Open Beauty Facts | Public site reachable. No photos acquired. | Requires a source and photo rights review before admission. |
| Open Products Facts | Public site reachable. No photos acquired. | Requires a source and photo rights review before admission. |
| Wikimedia Commons | Official file search returned results. The searched group was mainly historical or unrelated. No photos acquired. | File licences vary and require per-file verification. |

The local image register (local artifact, `.local/pilot/manifest.json`) binds each original to its exact URL, product page, uploader handle, download date, licence, dimensions and SHA-256. Product IDs are provisional design groups. Both images are unsplit. The two uploader licences cover the photos. Review the depicted rights before approving either image for the training corpus. Keep originals and derived crops local pending reuse and redistribution review.

[Open Food Facts terms](https://world.openfoodfacts.org/terms-of-use) · [Open Food Facts API guide](https://openfoodfacts.github.io/openfoodfacts-server/api/) · [CC BY-SA 3.0 licence](https://creativecommons.org/licenses/by-sa/3.0/)

## Annotation and admission

- Review original side, back, seal and lid panels. Prefer readable small text, inkjet stamps, glare, embossing and rotation.
- Group all views of a product and visually similar variants by design, including cross-source duplicates. Review near duplicates before locking splits. Reserve independently sourced and reviewed groups before tuning.
- Draw source-coordinate polygons for every text region in a detection panel. Delineate adjacent declaration values separately when visible. Mark illegible text as unreadable. The exporter writes PaddleOCR's ignore marker for those regions.
- Save visually checked, rectified line or word crops. Transcribe original case, punctuation, separators, currency and units. Keep unrepresentable characters in the annotation record and report the dictionary coverage gap.
- Record field labels and value regions separately. Log ambiguity and verified absence during adjudication. Keep OCR suggestions separate from trusted annotations.

The training manifest is a JSON object with an `independent_holdout_review` reference and an `images` array. Start from the candidate register. Fill in the reviewed `design_group`, `split` (`train`, `validation` or `holdout`), `reviewer`, `full_detection_review`, `reuse_status` (`approved`) and `annotation_status` (`verified`). Add `regions` with `id`, `points`, `text`, `unreadable` and, for selected readable regions, a `crop` with relative `path` and `sha256`. Add `fields` with `field`, `label_id`, `value_id` and exact visible `value`. Keep adjudication records for absent and ambiguous fields in the field evaluation corpus.
