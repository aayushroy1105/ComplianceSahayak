# Approval and release governance

The governance states are RESEARCH_CANDIDATE, SOURCE_VERIFIED, LEGAL_REVIEW_PENDING, LEGAL_REVIEW_COMPLETED, ENGINEERING_VALIDATED, RELEASE_APPROVED, ACTIVE, SUSPENDED and SUPERSEDED. Research metadata describes the workflow. It cannot advance a release.

1. Evidence custodians validate original bytes, amendments, locators and physical citations. Carry unresolved issues and quarantine entries forward.
2. An authorized qualified human signs a scope-specific decision through the Pass 7 handoff process. Bind reviewer authority, identity verification, exact candidate/version, source/release digest, provision/physical pages, temporal and territorial scope, rationale, evidence and exclusions. An approval of a narrow portion cannot authorize all versions or all jurisdictions.
3. An independent trusted adapter will verify the decision, signature or attestation, authorization window, supersession/revocation and exact scope before accepting the approval reference. Engineering validation requires scoped fixtures, counterexamples, provenance and security tests.
4. A separate release approver and explicitly authorized deployment procedure would determine release approval, activation, suspension or supersession in a future phase. Preserve UTC event timestamps, origin, exact release, reviewer authority and historical outcomes.
5. Unresolved dependencies and quarantine blocks must be positively reconciled and linked to authorized dispositions. Never remove or infer clearance from missing data. The Phase 8 research release remains entirely ineligible for production. Per-row quarantine hits in the mapping are exact provision matches and are not a complete clearance graph.

`release_blockers` verifies no claim itself. It calls an injected verifier with the exact release and rule version. Without an exact verified reference it reports APPROVAL_NOT_VERIFIED. It also diagnoses unvalidated engineering, open questions and quarantine. Even a synthetic verified approval returns ACTIVATION_UNAVAILABLE. No approval event or production integration is created. The active operational loader remains an independent existing interface.
