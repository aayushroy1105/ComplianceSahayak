# Independent real-package OCR acceptance

## Current evidence

The existing foil blister crop was transcribed from the photograph before
scoring. The [labels](../../tests/fixtures/ocr/foil-crop-label.json) pin its
hash and separate four visible fields from five outside the frame. It was
already referenced by a legacy regression and has only one reviewer. It is
photographed evidence for diagnosis, but cannot estimate real-world accuracy.
Phase 9 and 10 rendered-label results remain synthetic.

Capture with the OCR venv using `scripts/verification/benchmark_real_package.py
--capture legacy` and repeat with `--capture enhanced`. Save each JSON output.
Score both with the AI venv and `--score CAPTURE.json`. The same extractor is
used across the two OCR captures. Keep the legacy-extractor and prior-enhanced
runs deliberately pinned when a larger comparison set is available.

| Configuration | CER | WER | Visible exact | Outside-frame emissions | OCR time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Legacy recognizer, current extractor | 13.10% | 50.00% | 4/4 | 0/5 | 9.97 s |
| Enhanced recognizer, prior extractor | 25.00% | 41.67% | 4/4 | 1/5 | 11.07 s |
| Enhanced recognizer, compact-tax fragment exclusion | 25.00% | 41.67% | 4/4 | 0/5 | same capture |

Both recognized MRP 117.95 INR, quantity 15 capsules, manufacturing January
2026, and expiry December 2027. Enhanced OCR generated a second clipped
tax/quantity text block. The previous extractor scored that as a product
name at 0.9472. The new extraction guard rejects this boilerplate even with
compressed punctuation. Original OCR remains available. No model or
configuration was promoted from this single case. The measured false
attribution is a sample-specific error, not a false-positive rate estimate.

## Collection and annotation checklist

1. Collect permissioned original photos of full packages. Record package ID,
   category, sourcing/permission, country of sale and production where verified,
   panel, language, capture condition, device, and original file hash.
2. Cover Indian and international food, beverage, cosmetic, skincare, personal
   care, electronics and household packaging. Capture multiple independent
   packages per group. Include planar and curved surfaces, clear and faint
   stamps, reflective foil, dot matrix, blur, low resolution, small fonts,
   mixed scripts, and rotated views. Keep each package's views in one split.
3. Have two reviewers independently transcribe the visible text and label all
   nine fields while blinded to OCR predictions. Record original spelling,
   text region/polygon, normalized value, unit, date role and precision,
   visibility and certainty. Separate absent-on-package, out-of-frame,
   obscured, inapplicable and ambiguous states. Do not infer origin from an
   address or infer expiration from a manufacturing date.
4. Adjudicate differences with a third reviewer and retain all annotations
   and reasons. Freeze source hashes and divide packages into development
   and held-out sets. Retain an unaltered holdout for final scoring.
5. Compare pinned legacy OCR/extractor, enhanced baseline, and only candidates
   selected on development data. Score CER/WER using agreed reading order.
   Score exact values and units, field recall and false positives with
   explicit denominators. Build role confusion for manufacturer/importer
   and manufacturing/expiry labels. Report MRP, date and quantity separately.
6. Report timings and confidence reliability with denominators, confidence
   intervals and the package as sampling unit. Count unsupported emissions
   separately from abstention. Report changes per condition and aggregate.
