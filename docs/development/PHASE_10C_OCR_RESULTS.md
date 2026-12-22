# Phase 10C OCR results

**Independent validation is blocked.** There are zero independently
annotated holdout packages. Independent per-field precision, recall, F1,
false-positive and false-negative rates, localization and calibration are
unavailable. No confidence intervals are justified for the single known
photograph. This phase changed no OCR model, preprocessing or extractor.

## Existing captures rescored in Phase 10C

| Recognizer and data | CER | WER | Exact declarations | Unsupported emissions | Recognition time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Legacy, photographed foil | 13.10% | 50.00% | 4/4 | 0/5 out of frame | 9.973 s |
| Enhanced, photographed foil | 25.00% | 41.67% | 4/4 | 0/5 out of frame | 11.065 s |
| Legacy, synthetic mixed price | 0% | 0% | 12/12 | 0/5 expected abstentions | 1.337 s mean |
| Enhanced, synthetic mixed price | 0% | 0% | 12/12 | 0/5 expected abstentions | 1.615 s mean |

Both foil configurations use the current extractor. The historical enhanced
extractor produced one false Product Name emission on the same enhanced
capture. All four readable declarations remained exact after the Phase 10B
fix. Exact foil fields were 117.95 INR, 15 capsules, January 2026
manufacture, and December 2027 expiry. Other fields have zero readable
observations. The crop supplies one example for each measured field.

Both mixed-price recognizers reached 7/7 exact positive MRP labels and 5/5
abstentions with the existing parser. The prior parser scored 3/7 on the
same seven positives and 5/5 on the negatives. These are controlled,
synthetic parser results. Timing values come from existing captures and
were not remeasured during scoring.

Reproduce scoring with the AI environment and
[foil benchmark](../../scripts/verification/benchmark_real_package.py)
`--score CAPTURE.json` or
[price benchmark](../../scripts/verification/benchmark_mixed_prices.py)
`--ocr-input CAPTURE.json`. Capture JSON and current scores are in the
ignored local Phase 10B and Phase 10C verification directories. Follow the
[collection plan](https://github.com/aayushroy1105/ComplianceSahayak/blob/a68e1e68a7febec44adf20224cc97e94d8afa458/docs/development/PHASE_10C_OCR_DATA_COLLECTION_PLAN.md) before evaluating
new models or changes on independent evidence.
