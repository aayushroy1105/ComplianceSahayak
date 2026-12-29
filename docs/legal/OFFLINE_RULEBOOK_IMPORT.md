# Offline legal rulebook import

Run from the repository root with Python 3.9 or newer. The importer uses the Python standard library.

```sh
python3 scripts/verification/import_legal_rulebook_package.py
python3 -m unittest discover -s tests -p test_import_legal_rulebook_package.py -v
```

The defaults read the extracted package and clean ZIP in `local/legal-sources`
and stage the release outside the repository, as the importer requires, in `~/Downloads/ComplianceSahayak_Legal_Rulebook_Import_Staging`.
Use `--package`, `--zip`, and `--output` for a separate copy. The output
parent must exist. An exact replay compares all output files byte for byte
and writes nothing. A different or incomplete existing destination is left
in place. Choose a distinct output path for a different release. A failed
write may leave an incomplete destination. The manifest is written last.

## Release layout

- `original/` contains byte copies of the package's non-PDF files. It
  includes the original capture artifacts, Markdown, data and validator.
  The importer treats the validator as source material and does not execute it.
- `source_crosswalk.json` lists package-relative PDF paths, PDF digests,
  date assertions and matching repository ledger identities. A ledger
  match is a digest comparison against an existing source record. Use the
  supplied package when retrieving and verifying the original PDF bytes.
- `canonical_provisions.jsonl` and the other `canonical_*.json` files
  keep input records under `original` and derived values under
  `normalized`. The process preserves source claims separately from derived
  visual page coverage and leaves legal date selection empty.
- `page_provenance.json` separates direct provision citations from Hindi
  counterpart alignment. It records selected and alternate nonempty text
  artifacts and digests. Use the source language and OCR status from the
  original data. Provision confidence is displayed at provision scope.
  Individual page confidence is unknown when the package supplies none.
- `applicability_matrix.json` and `hindi_comparison.json` preserve research
  dimensions and language alignments. `unresolved_questions.json` preserves
  the six original Markdown sections, structured links and separately
  attributed supplemental material.
- `proposed_overlay.json` and `quarantine_inventory.json` carry reviewable
  proposals, source locators, blockers, confidence and reviewer roles.
  Proposals are unapplied. The inventory records the issues that block
  predicate execution or a source-backed conclusion.
- `import_validation_report.json` records validated counts, crosswalk
  totals, derived visual coverage and quarantine counts. A rejected run
  returns a JSON error on stderr. It stages no release for validation errors.
- `release_manifest.json` records the format, intended use, original member
  digests, supplemental citations and output digests. Compute
  `release_sha256` by removing that field, serializing the remaining
  object as sorted-key compact UTF-8 JSON with a trailing LF, and hashing
  the bytes with SHA-256. Verify output files against `output_sha256`
  and package members against `package_member_sha256`.

The importer validates exact ZIP/tree parity, manifest PDF bytes and sizes,
inventory, typed relationship targets, page bounds, reciprocal citation
links and unresolved question identities. It validates page bounds against
the manifest. The supplied validator and independent PDF page count are
separate verification steps. Original PDF bytes are intentionally retained in
the verified supplied package. A staging directory alone is not a standalone
archive of the PDFs. Rebuild with the same package and repository evidence
inputs to get the same release digest.

This is a research release with zero executable predicates. Existing
officer assessment, decision and lock flows do not read this artifact.
