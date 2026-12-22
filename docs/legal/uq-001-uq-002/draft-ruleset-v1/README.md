# ComplianceSahayak provisional legal ruleset v1

**Research cutoff 21 December 2026. Synthetic evaluator inputs only.** The local Officer Portal can read the rule catalogue as a separate manual-review version. It never runs the synthetic predicates on a dossier. The draft has no qualified legal approval. Its evaluator inputs are hypothetical fact findings.

## What runs

- **A (2)** checks Rule 24(b) commodity identity on an established wholesale package, and Rule 27(2)(d) Director name on a confirmed company application. The results concern only those clauses and the supplied synthetic event.
- **B (51)** contains provisional review records. The Rule 6(10A) review route selects the stated version and records relevant missing evidence. Other B records carry proposed conditions in the review registers and return `INCONCLUSIVE`.
- **C (11)** contains quarantined claims, superseded or contested text, or insufficient authority. It has no violation predicate.

The package stores all 43 obligations, 12 exemption families and nine proposed text operations in [rules.json](rules.json). Fields labelled inherited are leads, preserved as versioned source context. The independent decision and unresolved-review fields govern this package. An empty effective date means the draft takes no supported interval position for machine assessment. The source manifest follows accepted records and records source IDs, hashes and exact archive addresses. For event-date evidence consult the [chronology](../AMENDMENT_CHRONOLOGY.csv) and [original source register](../OFFICIAL_SOURCE_REGISTER.csv).

## Evidence contract

Pass a Python dictionary of synthetic findings. Use strict booleans. Missing keys and ambiguous observations should remain absent or `None`. A value of `False` for a tested field means an affirmative finding of defect from complete evidence. It never means “OCR did not return it.” The evaluator requires a verified dated event within the supported window, Indian central scope, explicit applicability, remaining exceptions excluded and consistent evidence. An exemption that may apply produces `INCONCLUSIVE` with a reason. The draft does not resolve close application cases or return a finding about all duties.

| Candidate | Required evidence for the bounded check |
| --- | --- |
| P6-DUTY-021 | Documented wholesale status, definite non-application of the similar-declaration proviso, proof of actual commodity and examination of the full package. The final input documents whether the printed identity satisfies the Rule 24(b) wording and chapeau. |
| P6-DUTY-038 | Verified completed company Rule 27 application within the applicable scope, complete official application and an affirmative finding on the named Director field. For a 1 June 2026 event specifically, require evidence placing it after Gazette publication. Personal liability is outside the check. |
| P6-DUTY-014 and 015 | Dated offer, imported-product evidence and responsible entity role. Independently document the origin query or selection and the sorting operation with observed results tied to the listing. Both versions remain manual review even when both functions are observed. |

`INCONCLUSIVE` never establishes violation. `PASS` establishes only the bounded synthetic field. `FAIL` is an isolated result on affirmatively disproved field compliance.

Run from this directory with `python3 -B -m unittest -v`. No third-party dependencies. See [recorded results](TEST_RESULTS.md).

### Event date and territory

Supply an ISO calendar date in YYYY-MM-DD form. The draft reads a supported start and exclusive end from the rule record. Category A execution also respects the research cutoff. The future July 2027 version can be identified for research and always routes to review. Use IN for the central review scope, or a State/UT code from the sibling matrix with an affirmative central_substantive_scope_confirmed finding. This field establishes only the synthetic central scope. It supplies no finding on local officer authority or applicable excise law. The matrix must travel with this directory.

Historical postponements, SOP effect, bilingual divergence and exemption eligibility remain outside automated outcomes. Evidence contracts for the two manual filter versions and Rule 26(b) are linked in rules.json.
