# OCR evidence status at Phase 10D closeout

**Independent validation remains blocked.** There are zero independently
annotated holdout packages, zero held-out images and zero adjudicated
holdout fields. No general precision, recall, calibration or real-package
accuracy estimate can be drawn. No OCR implementation, model, confidence
threshold, or parser was changed.

- **Real diagnostic:** One photographed blister-pack crop from one package,
  previously examined by one reviewer and used in regression. The four
  readable fields are MRP, net quantity, manufacturing date and expiry.
  Manufacturer, importer, product name, country of origin and consumer
  care are outside the frame. There are zero separately annotated
  unreadable ground-truth fields in this crop. Absence on the entire
  package was not established.
- **Synthetic mixed-price benchmark:** 12 contexts with seven MRP positives
  and five intended abstentions per recognizer. Evaluates a narrow
  price-versus-unit-price distinction.
- **Synthetic catalogue-style label:** One Phase 9 design, five correlated
  imaging conditions and 45 labelled slots. Separately, the synthetic coffee
  image exercises upload, recognition, extraction and dossier processing in
  the disposable smoke. Neither represents an independent product sample.

| Existing capture rescored in Phase 10D | CER | WER | Exact/abstention |
| --- | ---: | ---: | --- |
| Legacy blister crop | 13.10% | 50.00% | 4/4 readable, 0/5 emissions outside crop |
| Enhanced blister crop | 25.00% | 41.67% | 4/4 readable, 0/5 emissions outside crop |
| Legacy synthetic mixed prices | 0% | 0% | 7/7 MRP and 5/5 intended abstentions |
| Enhanced synthetic mixed prices | 0% | 0% | 7/7 MRP and 5/5 intended abstentions |

The established compact-tax guard prevents a prior false Product Name
emission on the enhanced foil capture. Phase 10D scoring used the same
recognizer outputs, so recognition latency was not remeasured by these
scores. The real Paddle smoke and 185 OCR and 196 AI suite executions
verify regression behaviour. They do not expand the real validation sample.

Collect permitted original images across the
[Phase 10C strata](https://github.com/aayushroy1105/ComplianceSahayak/blob/a68e1e68a7febec44adf20224cc97e94d8afa458/docs/development/PHASE_10C_OCR_DATA_COLLECTION_PLAN.md). Keep physical
products and near-identical designs together across splits. Have two blind
annotators and a separate adjudicator record all nine values, visibility and
bounding regions before exposing predictions. Distinguish unreadable from
out-of-frame and verified absence. Freeze provenance and report per-field
denominators with uncertainty. [Validation protocol](PHASE_10C_OCR_VALIDATION_PROTOCOL.md)

## Remediation verification

The disposable real PaddleOCR acceptance replay passed all three backend
cases. The full AI and extraction suite passed 197 tests. The OCR suite
passed 185 with the gated PaddleOCR smoke enabled. This work added validation and scoring tooling
for frozen independent holdouts. Its self-test exercised synthetic inputs,
package split checks, localization and visibility denominators. The
independent photographic denominator remains zero. [Holdout tool and
annotation contract](PHASE_10C_OCR_VALIDATION_PROTOCOL.md#remediation-holdout-tool)
