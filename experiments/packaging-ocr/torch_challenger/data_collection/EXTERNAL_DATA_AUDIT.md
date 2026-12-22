# External packaging annotation audit

## Mendeley Food Packaging OCR, version 1

Read the official 2.56 GB ZIP directory through its public download. Retrieved the README, all six label files and 12 CRC-checked image entries (four detector photos and eight recognition crops). The full image archive was not downloaded. The publisher lists Chia Zi Qi, Multimedia University and CC BY 4.0. The inspected records contain no image-level attribution, design identity, or description of whether annotation was manual or generated. The four detector samples included Kazidomi, Sainsbury's, Cameron's and Trader Joe's packaging. The sample does not establish Indian-market relevance. [Publisher and licence](https://data.mendeley.com/datasets/3cpx2fmn3r/1)

| Task | Train images | Validation images | Test images | Evidence |
| --- | ---: | ---: | ---: | --- |
| Detection | 8,736 | 1,092 | 1,092 | 280,757 polygon/transcription records. All label filenames match archive entries. |
| Recognition | 8,736 | 1,092 | 1,092 | 10,920 filename/transcription pairs. All label filenames match archive entries. |

All 108 polygons on the four sampled photos were geometrically valid and inside the image. Visible errors include multiple mismatched words on the Kazidomi panel and a false polygon on the background. The recognition sample included an illegible crop carrying a confident-looking published transcript and several rotated or soft crops. Exact-word quality is unmeasured across the archive. Recognition labels contained no Indic characters in the audited Unicode range. Detection labels include Indic characters, including characters outside the official recognition dictionary. Three detector groups share CRC and uncompressed byte size across published splits. This flags probable duplicate content. Product/design counts and full near-duplicate overlap remain unresolved. No exact SHA-256 matches were found among the 12 sampled files and the Indian inventories.

Admission remains pending image provenance, source rights, annotation quality, and product/design separation. Keep the archive as supplementary general packaging. No samples, labels or splits were admitted for PP-OCRv6 training. Label audit (local artifact, `external-audit/mendeley-label-audit.json`) · Sample audit (local artifact, `external-audit/mendeley-sample-audit.json`)

## Indian Legal Metrology leads

The ten cited Roboflow sources were probed individually. Each tested direct overview and export URL returned HTTP 403 in this environment. The public indexed overview for overall_uva reports 2,524 images, CC BY 4.0, and the six semantic object classes Brand_name, Due, Flavour, MRP, Net and Product_name. Three public demo thumbnail URLs were identified. The source did not expose downloadable annotations, polygon geometry, exact transcripts or image-level origin through the checked paths. A semantic category cannot establish text-region coverage. No export was admitted. [overall_uva](https://universe.roboflow.com/original-w8shk/overall_uva) · [Original lead registry](https://github.com/nikhilvirdi/SIH26034-Legal-Metrology) · Endpoint audit (local artifact, `external-audit/roboflow-endpoints.json`)

## Indian expansion and training eligibility

38 new original Open Food Facts photographs from eight previously absent barcodes across masala, mustard oil and ragi searches. One other image candidate was rejected during collection. No exact or perceptual matches were flagged at the current thresholds against the two earlier Indian cohorts or within this expansion. Design grouping still requires visual review. All 38 originals have attributable contributor-photo CC BY-SA 3.0 records and remain unsplit pending depicted-rights review. Original PP-OCRv6 Medium on MPS produced 899 unverified regions. One panel yielded no text. The expansion gallery and counts file are no longer included. [Open Food Facts terms](https://world.openfoodfacts.org/terms-of-use)

Recorded visual inspection for the 10-panel starter gallery separately. There are zero cleared Indian images and zero verified polygons, crops and exact transcripts. Both independent training preflights stopped before optimizer updates. The 68-image reserved split and original frozen set were not used. No new checkpoint, training timing, memory benchmark or accuracy metric exists for this intake.
