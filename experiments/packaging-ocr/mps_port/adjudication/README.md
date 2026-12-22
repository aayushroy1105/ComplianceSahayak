# Independent PP-OCRv6 comparison labels

Open the human review interface (local artifact, `../.local/independent-adjudication-final/index.html`). This dataset contains only the 15 photos from the four-way comparison. It is evaluation-only. The trainer exclusion registry records checksums, image IDs, product IDs and design groups. The two older reserved sets are outside this workflow.

Start with the default priority filter for the 93 numeric changes between A and D. Use Next unresolved to continue across photos. Then switch to All disagreements and undecoded boxes, followed by All prompts. Open the original for small print. The orange outline uses A geometry when available. The table shows A, C, B and D candidates, but the exact-text editor starts blank. Redraw boundaries, add genuinely missed text, reject false boxes, and link duplicate prompts to an already adjudicated region. Mark unreadable text illegible. Avoid reconstructing missing characters from an OCR candidate.

Label a value as MRP, manufacture date, expiry date, quantity, batch, unit price, or telephone where appropriate. Use one field group for the parts of a multi-region value, in corrected reading order. Verify complete panel coverage and resolve all prompts before completing a photo. Export the complete review batch. Keep the source-image reuse decisions in the separate register (local artifact, `../.local/independent-adjudication-final/reuse-decisions.json`). This cohort remains excluded from training even if reuse later receives approval.

## Score the exported review

Run from this experiment directory. Pass the batch export and the reuse register. The scorer validates the full-photo review for all 15 images, original byte hashes, the comparison output hash, reviewer and timestamp, source-frame polygons and links. It writes the verified annotations and scores into a fresh directory. The original inference outputs remain unchanged.

```bash
PY=../.local/mps/venv/bin/python
"$PY" -B adjudication/score.py \
  .local/independent-adjudication-final/queue.json \
  .local/four-way-evaluation/outputs.json \
  /path/to/ppocr-complete-adjudication.json \
  .local/independent-adjudication-final/reuse-decisions.json \
  .local/adjudicated-results
```

Detection counts all verified text polygons, including located illegible text. It uses maximum-cardinality one-to-one matching at polygon IoU ≥ 0.50, with IoU as the tie-breaker. Recognition CER and WER are end-to-end region-aligned edit rates. Missed readable regions contribute deletions. Extra recognitions contribute insertions. A recognition assigned to an illegible reference is excluded from text scoring. Scoring applies Unicode NFC and collapses whitespace. Case, punctuation, currency symbols and numeric separators remain significant. Numeric-token accuracy uses aligned tokens and reports precision separately so extra numerals are visible. Field exactness compares the ordered text of all polygons in the confirmed value. Null indicates no denominator. Latency comes from the same saved, warmed four-way inference.

The queue has 1,268 prompts, including all 93 priority numeric changes and 553 prompts with disagreements or undecoded-box events. The verified manifest is empty. Neither actual accuracy metrics nor new training results exist for this task.
