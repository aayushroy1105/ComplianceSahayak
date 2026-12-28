# Ruleset changes: provisional catalogue version 4

Checked 28 December 2026. **No rule here is legally approved.** The system reports what it read from the photos. It never states that a package complies or does not comply.

## Sources checked

- The Department of Consumer Affairs index at [consumeraffairs.gov.in](https://consumeraffairs.gov.in/pages/legal-metrology-act) lists Packaged Commodities amendments up to the Fourth Amendment Rules, 2026 (21 September 2026). No later amendment was listed.
- 39 documents on that index with "Packaged Commodities" in the title were downloaded. The files behind all 21 citations of version 3 have the same SHA-256 as the downloads, and each quoted requirement's words appear on the cited page.
- Pages with a text layer were read from it; scanned pages were read with local OCR or viewed. 25 pages had neither an English text layer nor OCR. They are Hindi halves of bilingual notifications, plus two one-page advisories that were viewed. The Hindi text was not compared with the English. The pages cited by new entries were viewed as images.
- Not checked: state enforcement rules, sector laws (food, drugs, medical devices, excise, customs), court decisions, and whether each PDF on the Department's site equals the e-Gazette copy.

## What changed in the application

Version 4 (`apps/backend/app/legal/gazette_review_v4.json`) is the catalogue a fresh demo activates. Versions 2 and 3 and the earlier research catalogue are unchanged, so stored assessments keep their meaning.

Each rule now shows one of:

| Status | Meaning |
| --- | --- |
| Detected | A value was read from the photos. Wording, format and correctness are not checked. |
| Not detected in these photos | No value was read. This is not a finding of a violation. |
| Officer must verify | The rule cannot be read from a value, the value is uncertain or officer-typed, a photo could not be read, the reading is out of date, the rule is conditional, or it applies to a category (electronics, cosmetics, garments and so on) that the photos do not confirm. |

The overall result is always inconclusive. General retail rules are listed first.

### Entries added or corrected

| Entry | Rule | Instrument | In force | PDF page | Change |
| --- | --- | --- | --- | --- | --- |
| `scope-chapter-ii` | 3 | G.S.R. 629(E) | 2018-01-01 | [2017 amendment](https://consumeraffairs.gov.in/public/upload/files/8(xii)_0_1732871346.pdf), p. 9 | Added: packages above 25 kg or 25 litre, some bags above 50 kg, industrial and institutional packs |
| `small-package-exemption` | 26(a) | G.S.R. 202(E) | 2011-04-01 | [2011 Rules](https://consumeraffairs.gov.in/public/upload/files/8_1732871406.pdf), p. 68 | Added |
| `pan-masala-no-exemption` | 26(a) proviso | G.S.R. 881(E) | 2026-02-01 | [Second Amendment 2025](https://consumeraffairs.gov.in/public/upload/files/2nd%20PCR%20Pan%20Masala_1764736734.pdf), p. 2 | Added |
| `medical-devices` | 2(h) proviso | G.S.R. 778(E) | 2025-10-24 | [Amendment 2025](https://consumeraffairs.gov.in/public/upload/files/267107_1761404707.pdf), p. 2 | Added |
| `unit-sale-price` | 6(11) | G.S.R. 226(E) | 2024-01-01 | [2022 amendment](https://consumeraffairs.gov.in/public/upload/files/GSR226_1732871458.pdf), p. 2 | Added |
| `import-stage` | 4, Explanation 2 | G.S.R. 418(E) | 2026-06-01 | unchanged | Date corrected from 29 May: issue dated 29 May, electronic ID on page 1 dated 1 June, in force on publication |
| `retail-party`, `retail-importer` | 6(1)(a) | G.S.R. 629(E) | unchanged | unchanged | Note added: food articles follow the Food Safety and Standards Act for name and address |
| `original-retail-date`, `retail-manufacture-amendment` | 6(1)(d) | unchanged | unchanged | unchanged | Note added: food articles follow food safety law for the date. The 2011 text names the 1954 Act; [G.S.R. 427(E)](https://consumeraffairs.gov.in/public/upload/files/8(v)_0_1732861119.pdf) of 5 June 2012 (p. 6, in force on publication) substitutes the Food Safety and Standards Act, 2006 |
| `retail-perishable-date` | 6(1)(da) | unchanged | unchanged | unchanged | Marked conditional, so a missing date reads "officer must verify" |

The 2011 to 2024 commencement chain: G.S.R. 779(E) named 1 April 2022. G.S.R. 226(E) named 1 October 2022, and G.S.R. 747(E), 859(E), 910(E), 60(E), 214(E), 412(E), 463(E), 640(E) and 714(E) moved that to 1 January 2024. G.S.R. 910(E) is not on the Department's list; it comes from the earlier [date reconciliation](uq-001-uq-002/PUBLICATION_DATE_RECONCILIATION.md) and was not downloaded again.

## Inventory of rule sets

| Rule set | Where | Size | Used by the code? |
| --- | --- | --- | --- |
| Gazette catalogue v4 | `apps/backend/app/legal/gazette_review_v4.json` | 26 entries | Yes: activated by a fresh demo |
| Gazette catalogue v3 and v2 | `gazette_review.json`, `gazette_review_v2.json` | 21 and 11 | Only for stored assessments or explicit activation |
| Research draft | `docs/legal/uq-001-uq-002/draft-ruleset-v1/rules.json` | 64 records | Only if activated with `--provisional-review`; demos used it until now. 37 of its 43 obligations have no effective date |
| Built-in evaluator | `apps/backend/app/services/workflow.py` | 9 fields and 2 date flags | Yes: the database default until another version is activated |
| Remediation catalogue | `apps/backend/app/legal/remediation_review_v1.json` | 77 obligations | Only with `REMEDIATION_REVIEW_ENABLED` |
| AI text corpus | `services/ai-ocr/legal_metrology_rules.md` | 32 headings | Loaded by the AI service; only `/ai/analyze` uses it, which the portal does not call. Effective dates are placeholders |
| AI rule engine | `services/ai-ocr/ai/services/rules/` | 3 presence checks | Same: not used by the portal |
| Phase 10C and 10D catalogues | `docs/legal/PHASE_10C_*`, `PHASE_10D_*` | 42 and 77 | Review scripts only |

## Duplicates and contradictions

- The same Rule 6 declaration duties appear in five places (v4, the research draft, the built-in evaluator, the AI corpus and the Phase 10 catalogues) with different dates and wording. Only v4 should be maintained.
- G.S.R. 418(E) was dated 29 May 2026 in Gazette catalogues v2 and v3, and 1 June 2026 in the built-in evaluator and the research draft.
- The built-in evaluator cites no rule for the expiry date field, although Rule 6(1)(da) exists.
- The AI corpus called itself a "Verified Source Corpus". Its title now says it is an unverified transcription.

## Still needs a lawyer

1. **Rule 26(a) provisos.** G.S.R. 784(E) omitted "the proviso" from 1 July 2012. G.S.R. 881(E) inserts text "after the first proviso". No notification restoring a proviso was found.
2. **Commencement of the 2021 and 2022 amendments.** The later extension notices amend the date of the 2022 Rules (G.S.R. 226(E)). Whether the 2021 changes to Rule 6(1)(d) and (e) also waited until 1 January 2024 is an interpretation.
3. **Scope of each rule for a given package.** Food, cosmetics, drugs, medical devices, electronics, garments and imported goods change which rules apply. The system does not decide this.
4. **Departmental advisories, which are not rules:** the [6 March 2023 advisory](https://consumeraffairs.gov.in/public/upload/files/2023.3.6%20farm%20produce%20upto%2050%20kg%20as%20per%20PCR_1732871747.pdf) says agricultural farm produce up to 50 kg is covered, although Rule 3(a) excludes packages above 25 kg. The [10 July 2023 advisory](https://consumeraffairs.gov.in/public/upload/files/2023.7.10%20Medical%20Devices%20revision%20of%20prices_1733228304.pdf) recalls that medical devices declared as drugs get no exemption under Rule 26(c).
5. **Exemptions and other provisions not encoded:** restaurant fast food and price-controlled drug formulations (Rule 26(b) and (c)), the "GM" marking for genetically modified food (Rule 6(7), inserted from 1 January 2013 by G.S.R. 427(E); later changes not traced), letter and numeral height, placement on the principal display panel, standard units, wholesale packages, registration, e-commerce listing duties beyond the two import filter entries, and everything under state enforcement.
6. **Approval.** Each v4 entry needs a qualified reviewer's sign-off before anyone relies on it.
