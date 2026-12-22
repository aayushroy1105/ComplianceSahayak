# Phase 10D test matrix

The candidate runs offline and its dossier outcome is always
`INCONCLUSIVE`. Clause-level evidence results are review inputs. The
fixtures contain synthetic facts with explicit references.

| Rule or control | Cases verified |
| --- | --- |
| Imported online listing, G.S.R. 128(E) | 30 June/1 July 2026 and 30 June/1 July 2027. Historical listing date independent of inspection date. Confirmed domestic, unknown import, missing and adverse direct filter observations. |
| Imported online listing, G.S.R. 312(E) | Before and at substitution, prior text superseded, qualifying imported offer. Confirms missing/negative/positive facts keep distinct states. |
| Listing evidence | Conflicting reports are retained and unresolved. Blank references cannot establish a sort observation or an event date. Conflicting dates cannot select a legal version. |
| Cosmetic batch relief, Rule 34(2)(a) | Exact 10 g and 25 ml thresholds, over-threshold quantities, non-soap and operative-rule prerequisites, units, missing values, zero, invalid numeric values and conflicting facts. |
| Cosmetic ingredients relief, Rule 34(7) | Upper solid/semi-solid and liquid boundaries, historical date, missing and conflicting facts. The separate cosmetic warning and PCR quantity rows survive. |
| Infant nutrition relief, Regulation 5(3)(b)(iv) | Day before/on 1 July 2027. Confirmed, excluded and missing sector classifications. Independent food label and PCR rows survive. |
| Source identity and history | Inherited 53 records present and verified, 42 Phase 10C rule IDs retained, source page bounds, source hashes, bidirectional links, Phase 10C digest, candidate ledger binding, MDR old text superseded, Jan Vishwas date and empty sign-off. |
| Coverage outside five executable clauses | Unsupported State/UT scope, unclear 25/50 kg overlap, package hierarchies, OCR visibility, other exemptions and competing interpretations remain review-only. Definitive legal fixtures were not run for these items because governing scope or source text is unresolved. |

All executable clauses link to [candidate tests](../../apps/backend/tests/test_phase10d_rulebook.py).
Run from `apps/backend` using `./venv/bin/python -m pytest -q tests/test_phase10d_rulebook.py`.
Operational suites, migration checks, browser checks and smoke results are
listed in the [engineering report](PHASE_10D_ENGINEERING_REPORT.md).
There is no Phase 10D DB migration, UI integration or activation interface.
Existing activation concurrency and downgrade safeguards were tested on
disposable PostgreSQL. No candidate activation was attempted.
