# Phase 10C independent OCR validation protocol

1. Pre-register sampling strata, acceptance targets and frozen configurations.
   Keep every capture of a physical product and near-identical packaging
   design in one split. Split development and holdout before tuning.
2. Hash original images and record permission, product design group,
   category, package form, panel, quality, language, conditions and capture
   device. Detect byte duplicates by SHA-256 and near duplicates by image
   similarity plus human review. Retain exclusions with reasons.
3. Have two independent reviewers mark each of the nine fields on the
   originals while blinded to predictions and one another. Store verbatim
   transcript, reading order, label role, units, dates and precision, and
   polygon when possible. Keep an immutable adjudication record.
4. Assign visibility per field and image. Use readable, ambiguous,
   out of frame, absent on the inspected surface, inapplicable, or unable
   to determine. Determine absence on the package only with complete
   evidence. Record separately any fact needing legal review.
5. Score pinned legacy recognizer/extractor, enhanced baseline, and the
   candidate chosen on development data. Save recognizer, parser, model and
   configuration versions and original-image hashes with each run. Score
   recognition before extraction, then score extraction on identical
   recognized inputs where the comparison isolates parser changes.
6. Publish aggregate and per-field scores stratified by category and image
   conditions. Bootstrap confidence intervals by package design group.
   Record median and p95 end-to-end latency on identical hardware, and
   report abstentions independently of scores on emitted predictions.

## Metrics and denominators

CER and WER sum edit distances over readable transcriptions divided by total
ground-truth characters and words respectively. Preserve raw exact scores.
For normalized scores, publish transformations and evaluate MRP, date and
quantity parsing separately to expose recognition errors.

Report exact and normalized matches over readable field slots. Count
precision over emitted scorable fields and recall over readable truth
slots. Report F1 from these denominators. An incorrect emission in a
readable slot is a false positive and a false negative for that field.
Measure false negatives over truth-positive slots and false emissions
over reviewed negative slots. Publish separately the out-of-frame emission
count and denominator. Missing-field rate counts abstentions among readable
slots. Keep unknown visibility out of confirmed-negative denominators.

Measure localization at a preregistered polygon overlap threshold with a
denominator of adjudicated localized positives. Record missing geometry
independently. Log manufacturer/importer, manufacture/expiry and
unit-price/MRP confusion. Explicitly count unrelated text emitted as
product name. Report reliability by confidence bin and Brier score with
sample counts and scope of emitted predictions. Track abstention coverage
alongside calibration. Avoid inferring legal compliance from these metrics.

A production estimate requires an untouched, adequately sized holdout,
same-package leakage checks, annotation adjudication and published uncertainty.

## Remediation holdout tool

Run `./venv/bin/python -m tools.score_independent_holdout MANIFEST.json`
from `services/ai-ocr/ai` to validate relative image paths, SHA-256 hashes,
permission records, design splits, annotations and adjudication. Add
`--predictions PREDICTIONS.json` to score a frozen run.

The manifest contains a `packages` array. Each item has `id`,
`design_group`, `split`, `permission_record`, and `images`. Key
`images` by panel and record its relative `path` and `sha256`. Set
`complete_panels` only when the full package was inspected. Each holdout
item has a `review` with two blind `annotators`, an `adjudicator`
and an `adjudication_record`. Each annotator and the adjudicated review
supply all nine keyed `fields`. Use the visibility values
`READABLE`, `AMBIGUOUS`, `OUT_OF_FRAME`, `SURFACE_ABSENT`,
`PACKAGE_ABSENT`, `INAPPLICABLE`, and `UNKNOWN`. A readable field
needs `value` and `panel`. Add `box` as normalized
`[left, top, right, bottom]` when known and record readable panel
transcripts in `readable_transcripts`.

The predictions object identifies `config_sha256` and has a
`packages` object keyed by holdout package ID. Per package, include
`image_sha256`, `transcripts` and `fields`. Positive predictions
use `extraction_status: "FOUND"` and the existing extraction result
shape. Add a normalized `box`, `panel` and optional `confidence`
for localization and calibration. The tool separates confirmed absence
from surface and visibility conditions. It reports grouped bootstrap
intervals when multiple design groups are available.

The tool detects exact duplicate images. Near-duplicate review and the
independence of annotators still require the protocol above. Its
localization metric uses normalized rectangular overlap at 0.5.
