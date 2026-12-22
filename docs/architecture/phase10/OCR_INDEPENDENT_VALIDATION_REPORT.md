# Independent OCR validation

**Independent holdout denominator is zero.** No permissioned independent packages, design groups, original images, adjudicated fields, reference characters, or reference words were supplied. Real-world accuracy, error rates and calibration remain unestimated. [Dataset manifest](OCR_DATASET_MANIFEST.json)

The repository foil crop matched its prior hash. It already served as a regression example and its one reviewed transcription covers an incomplete package. It lacks independently documented permission and adjudication for this holdout. The synthetic workflow photograph is also excluded.

The updated scorer freezes the exact manifest before scoring and verifies original image hashes and prediction configuration. It enforces separate real and fixture modes. Existing independent blind annotation, adjudication, grouped splits, visibility labels and package grouping remain in force. It reports CER/WER, declaration-field exact match, explicit false positive and false negative counts, confidence bins and Brier score, out-of-frame emissions, box localization and design-group bootstrap intervals.

Before collecting metrics, obtain permissioned originals, keep each package/design in one split, attach two blind independent label sets and a third adjudication, then freeze the manifest. Predictions must provide its SHA-256 and the pinned model/configuration SHA-256. Retain coverage, absent-on-complete-package and unreadable denominators separately. No model or extraction configuration was modified.
