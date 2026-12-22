# Shadow engine architecture

The Phase 8 contracts and all nine narrative files plus both manifest/matrix files were reviewed with the existing workflow evaluator, legal ruleset loader, optional remediation evaluator, seals, repositories and authorization endpoints. The Phase 8 JSON and CSV agree on 43 ordered candidate IDs. Their research release is the Pass 7.2.2 archive, whose historical ID ending in 7.2.1 was intentionally retained in its manifest.

## Read path

1. Authenticate with the existing session and CSRF controls. Resolve dossier and assignment through `inspection_service.get_inspection`.
2. Load configured Phase 8 mapping bytes using an out-of-band SHA-256 pin. Separate original assertions and normalized review metadata. Lookups return fresh copies. Exact candidate IDs and mapping digest act as the research version identifier.
3. Check the requested research release ID and archive SHA-256. Resolve the mapping's parent with `legal_corpus_review.verified_release`. This replays existing immutable corpus identity, membership, objects and projections. Verify source identifiers, checksums, physical page bounds and exact pinned provision/page relationships when a provision ID is supplied. Clause wording without a pinned provision is exposed as a research locator.
4. Retrieve an optional existing remediation snapshot through its existing integrity, revision, image and supersession checks. Recheck assignment and dossier generation before returning. Nil snapshots, stale snapshots, missing roles and unresolved version assertions are visible in the resulting diagnostics.
5. Return a technical response with no persisted row, no audit mutation, and no interaction with the active evaluator. The read transaction ends through the existing session dependency.

The independent typed engine uses Phase 8's `prepare_assessment` and the same central image/document provenance model. It maps verified input availability, scope and conflict to shadow states. Its caller supplies trusted artifact readers. It does not return official PASS or FAIL. The HTTP research path exposes unresolved real-source versions and blockers separately because an operative date cannot be selected from unapproved text.

Existing APIs still evaluate using the legacy active pointer and optional standalone remediation rulebook. New routes do not invoke either evaluator or route their results into the workflow. No new migration, table or official assessment type is needed for read-only preparation.
