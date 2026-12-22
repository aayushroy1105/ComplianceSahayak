# Rule engine architecture

Phase 8 adds a read-only preparation boundary in `app.services.rule_registry`. It selects a pinned version, verifies citations and checks evidence readiness. It registers no route, invokes no predicate and persists no result.

## Existing application flow

1. AI extraction and officer edits create declaration/evidence revisions. Extraction provides observations.
2. `api/routes/workflow.py` serves assessment and reassessment. It reads the `legal_ruleset` singleton and evaluates the dossier under the selected existing evaluator. `services/workflow.py` implements the bundled evidence review and `services/gazette_review.py` dispatches existing Gazette review catalogues. Missing findings are represented as evidence or applicability gaps.
3. `inspection_assessments` persists the declaration revision, evidence revision, ruleset version and image manifest. Officer decisions are independent records tied to assessment and sequence. Dossier lock checks assignment, matching current assessment, evidence manifest and any required officer acknowledgement. Reporting, map and analytics consume those existing projections.
4. Opt-in remediation routes can resolve a sealed legal corpus through `legal_corpus_review.verified_release` and publish immutable candidate snapshots independently of operational assessments. The prototype review-expression engine in `remediation_review.py` remains separate. The Phase 8 module does not register the Pass 7.2.2 duties in either evaluator.

## Controlled integration boundary

- Resolve the accepted release ID and digest with the existing corpus integrity layer before exposing source IDs, bytes and physical page counts. Reuse `LegalSourceStore` and existing immutable corpus records and artifact links instead of introducing a second PDF store.
- Keep Phase 8 mapping and research amendments outside live runtime. The Pass 7.2.2 supplement format differs from the current accepted Pass 1.1 importer format. A reviewed adapter can later preserve its manifest/payload digest and validate normalized links before persisting a separate corpus release. Existing importers remain unchanged.
- Populate `Registry` from a single verified immutable release. A complete release snapshot holds every available version for a stable rule ID, including historical rows and unresolved overlays. An incomplete predecessor graph is rejected. Published/selected intervals remain separate from raw candidate assertions.
- Supply evidence from repository-owned snapshots after existing authorization checks. Pass the same release and dossier revision pin through the preparation and future evaluator transaction. Persist a future immutable outcome with evaluation time, outcome, rule version, release digest, exact citations and observation IDs/hashes. A re-evaluation appends a new record.
- Reuse `RequirementOutcome` for PASS, FAIL, NOT_APPLICABLE, INCONCLUSIVE and NOT_ASSESSED. The first three require a separately authorized future evaluator and enough affirmative proof. Phase 8 emits INCONCLUSIVE for unresolved inputs and NOT_ASSESSED if the technical preflight passes with execution unavailable.

Any future presentation or APIs need owner review. This change uses no UI, route, schema migration, deployment or feature flag.
