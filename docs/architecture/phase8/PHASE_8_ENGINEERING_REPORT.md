# ComplianceSahayak Phase 8 engineering report

6 December 2026

Phase 8 adds a versioned registry contract, evidence-bound assessment preparation and release guard diagnostics without changing any running assessment path. All 43 research candidates are mapped. The contract has no production activation path and returns technical readiness outcomes only.

## Implementation and verification

- One isolated backend module implements immutable registry records, source and exact release pinning, predecessor checks, event-date selection, scope checking, typed observations, calibration, integrity checks and conflict handling. It reuses the existing assessment outcome enum and is designed for the existing legal corpus and hash store.
- Governance validates blockers and requires external verification of any future human approval reference. It cannot record approval or activate a version. The machine mapping preserves six open question records and 79 blocking quarantine entries from the research release.
- Ten new synthetic tests passed. The complete backend, existing officer workflow, authentication and browser suites passed on disposable infrastructure. No application route, migration, UI, live settings, active ruleset or prior assessment was changed.

## Repository and release audit

The audit inventoried current source roots, deployment/verification scripts, legacy evidence path, documentation, model and migration surfaces, frontend and API call paths and colocated tests. CodeGraph traced existing assessment and decision dependencies. Current deployment roots are `apps/frontend`, `apps/backend` and `services/ai-ocr`. Historical uploads were preserved at their existing paths.

The supplied ZIP is identified by SHA-256 `93968367225d4e5a61fd11f4eed473b6867782097b26dd782642858693162b74`. Its manifest retains release ID `AI-LR-2026-12-06-PASS7.2.1` and declares the Pass 7.2.2 metadata cleanup. All 28 current payload hashes matched. Three changed payload hashes in the separately labeled older hash set differed as expected. The parent is `900b1047-c3e9-5292-bc96-d59589f7eaa1` with digest `c1c297405f1b6455a26093cc6b02ebd95cd8a3c7b40a3bd748dd505f5a727900`. The quarantine bytes match the accepted parent. Archive content was used as evidence and research metadata, including its release notes.

Verified 67 source-index entries covering 65 unique PDFs in the handoff and 44 cited candidate source references with matching hashes and valid physical page bounds. This is file and citation integrity. Qualified legal effect and semantic completeness remain open. Release counts are 43 candidates, 12 exemption records, nine proposed amendment operations, 23 evidence records, six open questions and 79 preserved quarantines.

## Mapping summary

| Classification | Candidate count |
| --- | ---: |
| Existing capability, including partial observation coverage | 7 |
| Engineering-ready after legal approval | 2 |
| Requires additional evidence infrastructure | 13 |
| Requires physical measurement | 7 |
| Requires external integration | 5 |
| Requires jurisdiction-specific configuration | 1 |
| Legal interpretation blocker | 7 |
| Historical-only | 1 |

Each row has a primary classification. Additional dependencies are recorded in separate fields. No capability classification authorizes a legal determination. Read [the CSV matrix](OBLIGATION_IMPLEMENTATION_MATRIX.csv) or [the pinned research mapping](RULE_CANDIDATE_MAPPING.json).

## Deliverables

- [Rule engine architecture](RULE_ENGINE_ARCHITECTURE.md)
- [Registry schema](RULE_REGISTRY_SCHEMA.md)
- [Evidence architecture](EVIDENCE_ARCHITECTURE.md)
- [Version and applicability design](VERSION_APPLICABILITY_DESIGN.md)
- [Approval and release governance](APPROVAL_AND_RELEASE_GOVERNANCE.md)
- [Security, preservation and exact changed files](PHASE_8_SECURITY_AND_PRESERVATION_REPORT.md)
- [Test results](PHASE_8_TEST_RESULTS.md)
- [Engineering blockers](REMAINING_ENGINEERING_BLOCKERS.md)

**Release disposition.** Zero newly approved legal rules. Zero newly activated predicates. Zero changes to the active ruleset. Phase 9 is outside this delivery.
