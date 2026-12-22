# Phase 10C qualified legal review package

## Review materials

Use the [source register](PHASE_10C_SOURCE_REGISTER.json),
[reconciliation](PHASE_10C_SOURCE_RECONCILIATION.md),
[category and field coverage matrix](PHASE_10C_CATEGORY_COVERAGE_MATRIX.md),
[exemptions](PHASE_10C_EXEMPTION_REGISTER.md) and
[obligation catalogue](PHASE_10C_OBLIGATION_CATALOGUE.json).
The catalogue records page, clause, excerpt, scope, evidence, dates when
known and open questions. It links to the prior immutable v3 hash. Use the
original PDF and verify the cited ruling text, all exception clauses, and
effective dates before approving an interpretation.

1. Assign the central baseline to a qualified Legal Metrology reviewer.
   Assign food, drugs, cosmetics and excise overlap to qualified reviewers
   in each domain. Reconcile conflicting conclusions jointly.
2. For each obligation, verify original identity/page/hash, exact legal
   wording, event date basis, earlier and later amendments, scope,
   exception, parallel law and expected evidence.
3. Test positive and negative cases including boundaries and incomplete
   evidence. Link to a reproducible fixture. The [test matrix](https://github.com/aayushroy1105/ComplianceSahayak/blob/a68e1e68a7febec44adf20224cc97e94d8afa458/docs/project/PHASE_10C_TEST_MATRIX.md)
   marks what the current fixtures cannot assert.
4. Record reviewer identity, role, date, reviewed provision IDs,
   approved interpretation or requested change, scope limits and unresolved
   items in the [sign-off register](PHASE_10C_LEGAL_REVIEW_SIGNOFF.json).
   Zero approvals were received during this phase.

Incorrect scope can suppress a required declaration or generate an
unsupported violation. Wrong effective dates can change historical
interpretation. A broad exception can remove a parallel obligation that
remains in force. For these reasons the Phase 10C preview only reports
scope and evidence states and leaves the assessment inconclusive.

## Activation procedure after review

Phase 10C has no database activation path. To prepare a reviewed candidate,
create a new immutable release after closing the
[unresolved questions](PHASE_10C_UNRESOLVED_QUESTIONS.md). Integrate it
with the existing versioned assessment workflow. Exercise activation,
projection invalidation, preservation of historical findings and locking
on disposable PostgreSQL. Require legal approval for the intended
scope and test evidence for each decision-grade branch.

After separate owner authorization, back up database and evidence as one
consistent restore point. Record the active version, pause writes, verify
target database and release hash, and use the existing activation policy.
Check readiness, historical readback, active evidence bindings and current
projection invalidation before opening writes. Reassessment remains an
explicit officer action. Rollback of legal content needs a new immutable
version. No Phase 10C activation was attempted.
