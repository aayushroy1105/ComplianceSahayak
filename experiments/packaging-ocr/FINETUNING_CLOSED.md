# PP-OCRv6 Medium fine-tuning closure

**Decision: NO-GO.** The project retired the experimental fine-tuning infrastructure. The final campaign showed native-digit recognition on generated images, but precision on printed declarations remains the goal. With the same continued detector, the final recognizer improved exact lines on dense generated panels from 154/849 to 172/849 while exact numeric tokens fell from 479/735 to 447/735. Six of 220 English test crops still contained Indic substitutions. The best new detector scored 92.57% F1, against 92.88% for its parent.

No human-verified, reuse-cleared real training examples were available. The project also found zero eligible independent real evaluation photos. The previous 15-photo cohort remains an exploratory evaluation set. It is preserved with its AI-adjudicated references and audit records.

## Completed work

- The Apple M5 PyTorch port ran the PP-OCRv6 Medium detector with DBLoss and the recognizer with CTC and NRTR. The pilot recorded 8 detector and 32 balanced recognizer pseudo-label updates. The synthetic packaging transfer campaign completed 552 updates and the multilingual continuation completed 3,396.
- The final M5 campaign completed 4,836 updates across native-digit expansion, English replay and distillation, and two detector graphics experiments. Automatic CPU fallback was disabled. It added 20 native digits to the previously expanded dictionary while retaining original token indices. On generated crops, exact numeric tokens rose from 283/480 to 471/480 and native-digit sequences from 0/176 to 155/176. English exact numeric tokens moved from 235/240 to 236/240. These numbers describe generated crops.
- On the historical 75-reference AI-reviewed subset, the official pair scored 20/75 exact lines and 29/90 numeric tokens. The prior expanded recognizer with the original detector scored 26/75 and 46/90. The prior combined pair scored 22/75 and 49/90. No final-campaign checkpoint was evaluated against this cohort. Preserved adjudication report (local artifact, `mps_port/.local/ai-visual-adjudication/REPORT.md`)

## Historical checkpoints

The SHA-256 hashes below identify **deleted experimental checkpoint files**. The paths are historical references.

| Campaign | Historical checkpoint under `mps_port/.local/` | SHA-256 |
| --- | --- | --- |
| Pseudo-label detector | `self-train-det/update-008.pt` | `1ffff7f7346969feceb9ef29927b243b573a80f9f45d3f8d9b1685743ea5858e` |
| Pseudo-label recognizer | `self-train-rec-balanced/update-032.pt` | `0c1c9072ac771defd41d351c0d4cb34105f27fc45f321737c099dd2db387f5ba` |
| Synthetic transfer detector | `packaging-transfer/dense-detector/epoch-2.pt` | `9de15e50fd7ff931653069d48310f00e95d6598809906ff9354d3e73701243f6` |
| Synthetic transfer recognizer | `packaging-transfer/recognizer/epoch-3.pt` | `9311af48b018d2d4231096664fd23257d2bc779bd099143037204c1362f1520a` |
| Multilingual detector | `multilingual-transfer/detector/epoch-04.pt` | `360c9d125239516449daffe719afc6af947e9f42547435d9a85b90cdf37c3802` |
| Expanded recognizer | `multilingual-transfer/balanced-recognizer/epoch-01.pt` | `58cc0154e4eca4ed80217bae95f22eb9dddf4e1ebf1b3de475708b0c13399852` |
| Final detector | `final-campaign/detector/epoch-01.pt` | `b429329d0165dafec4547bb39ad1e4bb172394342de8b8b16ce0ebfcfc70e428` |
| Final recognizer | `final-campaign/guard/epoch-03.pt` | `db4f7b637e032e4bd2760e1cbf26d8c182489489e838115012cc1ed69aa0a77b` |

## Retirement scope

Removed the four campaign and transfer artifact families, pseudo-label data and weights, converted and intermediate weights, the custom MPS port and training scripts, its dedicated Python environment, the Swift renderer cache, training renderers and manifests, downloaded experiment photo copies, Mendeley sample files, and acquisition caches. The cleanup manifest records their paths and sizes. [Cleanup manifest](FINETUNING_CLEANUP.json)

Retained the original production PaddleOCR PP-OCRv6 Medium English detector and recognizer, their official weights and dictionary, inference configuration, production environment, official experiment input copies, and the two small vendor Git checkouts. Retained the 68 reserved originals plus their inventory and the 15 adjudication originals plus the associated outputs, review records and utilities. The frozen 35-product corpus could not be located for a direct checksum comparison and was outside the deletion plan. Attribution and reuse records remain in the original data collection directories.

Reconsider model fine-tuning only when reuse-cleared real training data with verified text and geometry is available, along with an independently annotated evaluation cohort. The prior decision gate requires at least five percentage points of improvement in exact numeric-token accuracy over the experimental baseline, with meaningful exact-line or field gains and acceptable results on MRP, quantity, dates and English recognition.

## Verification

The production live PaddleOCR smoke test passed before and after cleanup. Both runs loaded PP-OCRv6 Medium from the established PaddleX cache. The original checkpoint and configuration hashes matched. The protected photo and audit file hashes also matched. Git branch, HEAD, the index bytes, and content fingerprints of 631 other Git-visible files matched the starting snapshot. No experiment training process appeared in the post-cleanup process check.

Removed files occupied 13,924,302,848 bytes on disk. Available space on the volume increased by 13,926,400,000 bytes during cleanup.
