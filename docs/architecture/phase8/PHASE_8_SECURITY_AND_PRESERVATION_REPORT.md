# Security and preservation report

The active database was outside the audit boundary. The demo controller names `compliance_demo` and starts the frontend/proxy at default port 8780. These are documented/configured identifiers, not measurements from the running process or database. Database code reads active scope from `legal_ruleset.id = 1`. The initial migration and bundled backend name `PCR evidence review 2026-11-27 v2`. The live row's actual value and history remain unverified, since confirming them would require live access. The existing source default `REMEDIATION_REVIEW_ENABLED=False` gates separate candidate routes. `MOCK_AI=False` is the other relevant source default. No Phase 8 flag or deploy change was introduced.

The new registry has no API route, database write, filesystem write, network access, policy lookup or activation call. Its verification inputs are trusted adapters for future integration. Existing cookie/session checks, role and assignment controls, CSRF, audit, officer decision, lock and unlock paths were exercised by the regression suites. No evidence or rule outcome emitted by the new module can enter the active workflow.

## Opening and closing repository state

- Branch `main` and HEAD `e775e81756b037ad56c68145aa9e65aee1159f97`.
- Raw index SHA-256 `4dd4216c2f073aa05b20bf74d25e25f3b4df89303271991b17cf1cd2cbe9aacc`.
- Staged binary diff SHA-256 `e3fd50c4c50b8e27fc2c8cf6504d47725529773eae0f97ffe34641e66b9a78b6`.
- Unstaged tracked binary diff SHA-256 `7641fed1b15e67856004cbc392b137383806dc13a1b0a7009cba8ea620c54a70`.
- Opening untracked path-list SHA-256 `4b624d6d5be5c00def9cf7e06cdb20ae4956d4dc51f008d68e676a6a7a4dbaa8`.
- Opening per-path untracked hash inventory SHA-256 `f80be3777b6d58aaddacafc2ff01da57ac7b218206bfcdad0abe6854b1539b6d`.

Raw opening snapshots and the complete existing untracked path/hash inventory are retained under local mode-restricted `/tmp/cs-phase8.e9SXIY`. Existing tracked diffs, index bytes and every opening untracked file hash were compared after engineering. The only additions are listed below. No operation staged, committed, pushed, switched branches or rewrote Git history.

Demo services and the live database were not queried or changed. Tests used temporary cluster directories, arbitrary loopback ports, test credentials and purpose-specific database markers. The accepted source packages, source PDFs, `SIH_BACKEND`, historical upload paths and recovery copy were outside the write scope. The existing officer portal was untouched.

## Exact changed files

All paths below are new in the working tree.

- `apps/backend/app/services/rule_registry.py`
- `apps/backend/tests/test_rule_registry.py`
- `docs/architecture/phase8/PHASE_8_ENGINEERING_REPORT.md`
- `docs/architecture/phase8/RULE_ENGINE_ARCHITECTURE.md`
- `docs/architecture/phase8/RULE_REGISTRY_SCHEMA.md`
- `docs/architecture/phase8/OBLIGATION_IMPLEMENTATION_MATRIX.csv`
- `docs/architecture/phase8/EVIDENCE_ARCHITECTURE.md`
- `docs/architecture/phase8/VERSION_APPLICABILITY_DESIGN.md`
- `docs/architecture/phase8/APPROVAL_AND_RELEASE_GOVERNANCE.md`
- `docs/architecture/phase8/RULE_CANDIDATE_MAPPING.json`
- `docs/architecture/phase8/SECURITY_AND_PRESERVATION_REPORT.md`
- `docs/architecture/phase8/TEST_RESULTS.md`
- `docs/architecture/phase8/REMAINING_ENGINEERING_BLOCKERS.md`
