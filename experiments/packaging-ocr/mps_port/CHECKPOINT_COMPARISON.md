# PP-OCRv6 Medium four-way checkpoint comparison

Interactive report (local artifact, `.local/four-way-evaluation/index.html`) · Raw outputs (local artifact, `.local/four-way-evaluation/outputs.json`) · Metrics (local artifact, `.local/four-way-evaluation/metrics.json`) · Numeric spot checks (local artifact, `.local/four-way-evaluation/spot-checks.json`)

The four pairs ran on the M5 with automatic CPU fallback disabled. Each saw the same 15 originals, representing 15 product IDs, including three from the most recent expansion and two from the earlier expansion. Selection excluded reserved identities and the pseudo-label pilot products, original hashes and design groups. It also excluded potential same-family and close perceptual matches. This is a diagnostic sample. No source photo was approved for training by this evaluation.

The port used identical resize, DB postprocessing, perspective crop and CTC decoding settings. Each pair was warmed once and processing order rotated across images. Timing includes resizing, model prediction, boxing, crop processing and text decoding, with MPS synchronization. It excludes reading and decoding the source photo, warmup, and model loading.

| Pair | Detector | Recognizer | Raw boxes | Text regions | Median text confidence | Median / P90 latency |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| A | Original | Original | 1,134 | 1,026 | 0.9963 | 680 / 1,593 ms |
| B | Updated | Original | 1,124 | 1,023 | 0.9964 | 638 / 1,575 ms |
| C | Original | Updated | 1,134 | 1,058 | 0.9882 | 705 / 1,626 ms |
| D | Updated | Updated | 1,124 | 1,048 | 0.9880 | 692 / 1,621 ms |

Every configuration produced text on every photo. A and C produced identical raw geometry. B and D likewise produced identical raw geometry. With one-to-one polygon matching at IoU ≥ 0.50, D versus A had 284 matched transcript changes, including 93 numeric-token changes, plus 40 candidate-only and 18 baseline-only text regions. Baseline-only regions occurred on eight photos. Unpaired regions can reflect shifts, fragmentation, or empty decoding and require visual adjudication.

Visual spot checks identified dropped separators in dates, 5/S confusion in a batch and a lost rupee symbol. The updated recognizer corrected the quantity 150gm in one image. Both updated components also recovered a barcode in one crop. A customer-care line showed an unsupported +998 prefix under C and D, while the source prints +91. This is a suspected hallucination or substitution. Crops used in the spot checks (local artifact, `.local/four-way-evaluation/numeric-audit.jpg`)

Use A to seed annotation and C as a disagreement view. C keeps the baseline geometry, so it isolates recognition changes for a reviewer. Keep all spot checks unverified until a reviewer adjudicates the original coordinates and exact text. Start any subsequent supervised run only after eligible reviewed development labels and image reuse decisions exist. There was no training or measured accuracy comparison in this run.
