# Ruleset changes: provisional catalogue versions 4 and 5

Checked 28 and 29 December 2026. **No rule here is legally approved.** The system reports what it read from the photos. It never states that a package complies or does not comply.

## Version 5 (29 December 2026)

`apps/backend/app/legal/gazette_review_v5.json` is the catalogue a fresh demo activates. Version 4 and older are unchanged and give the same results as before. Sources: the 41 documents in [RULES_MANIFEST.md](RULES_MANIFEST.md); wording and history in [CONSOLIDATED_RETAIL_PROVISIONS.md](CONSOLIDATED_RETAIL_PROVISIONS.md).

It has 69 entries of three types:

| Type | Entries | What it shows |
| --- | --: | --- |
| Value check | 17 | Detected, not detected in these photos, or officer must verify |
| Format check | 5 | An observation about certain OCR text (price wording, units, quantity words, contact channels, PIN code). Never a finding of breach |
| Officer checklist | 47 | Always "officer must verify": size, placement, legibility, stickers, GM and dot marks, exemptions, e-commerce, wholesale, registration |

A requirement is quoted from the cited page unless it is marked as a summary; the screen says which. An omitted provision can now carry an end date. The screen and the report list checklist items separately.

### Errors found in version 4 and corrected

- Consumer care quoted the 2011 words ("E-mail address, if available"). G.S.R. 385(E) replaced them from 1 January 2016.
- Retail sale price quoted only the 2011 words. There are now dated entries for 2018 and 2024.
- The cosmetics dot entry dropped the opening words of Rule 6(4A), which make the dot permitted rather than required from 21 September 2026. The mandatory Rule 6(8), in force 1 July 2014 to 20 September 2026, was missing.
- The tobacco exception to the small-package exemption (from 1 January 2016) was missing.

### Entries changed or added in version 5

Publication dates now follow the Gazette mastheads for G.S.R. 202(E), 137, 779(E) and 784(E).

| Entry | Type | Rule | Instrument and PDF page | In force | Change |
| --- | --- | --- | --- | --- | --- |
| `cosmetic-mark` | checklist | Rule 6(4A)(d) | G.S.R. 826(E), p. 2 | 2026-09-21 | Changed |
| `original-retail-date` | value | Rule 6(1)(d), opening text | G.S.R. 202(E), p. 43 | 2011-04-01 | Changed |
| `retail-manufacture-amendment` | value | G.S.R. 779(E), paragraph 5(i), amending Rule 6(1)(d) | G.S.R. 779(E), p. 3 | 2024-01-01 | Changed |
| `scope-chapter-ii` | checklist | Rule 3 | G.S.R. 629(E), p. 9 | 2018-01-01 | Changed |
| `small-package-exemption` | checklist | Rule 26(a) | G.S.R. 202(E), p. 68 | 2011-04-01 | Changed |
| `cosmetic-dot-required` | checklist | Rule 6(8) | G.S.R. 137, p. 2 | 2014-07-01 to before 2026-09-21 | Added |
| `garment-scope-2023` | checklist | Rule 26(f), as amended | G.S.R. 722(E), p. 4 | 2023-10-06 | Added, summary |
| `retail-price-inclusive` | value | Rule 6(1)(e), as amended | G.S.R. 629(E), p. 10 | 2018-01-01 | Added |
| `retail-price-currency` | value | Rule 6(1)(e), as amended | G.S.R. 779(E), p. 3 | 2024-01-01 | Added, summary |
| `retail-contact-2016` | value | Rule 6(2), as substituted | G.S.R. 385(E), p. 4 | 2016-01-01 | Added |
| `scope-chapter-ii-2011` | checklist | Rule 3, original | G.S.R. 202(E), p. 41 | 2011-04-01 | Added |
| `tobacco-no-exemption` | checklist | Rule 26(a), proviso | G.S.R. 385(E), p. 5 | 2016-01-01 | Added |
| `format-price-wording` | format | Rule 6(1)(e) | G.S.R. 629(E), p. 10 | 2018-01-01 | Added |
| `format-si-units` | format | Rule 13(5)(i) | G.S.R. 202(E), p. 55 | 2011-04-01 | Added |
| `format-quantity-words` | format | Rule 12(6) | G.S.R. 784(E), p. 2 | 2012-07-01 | Added |
| `format-contact-channels` | format | Rule 6(2) | G.S.R. 385(E), p. 4 | 2016-01-01 | Added |
| `format-address-pin` | format | Rule 10(1), Explanation 1 | G.S.R. 629(E), p. 12 | 2018-01-01 | Added |
| `letter-height` | checklist | Rule 7(2) and (3) | G.S.R. 202(E), p. 47-48 | 2011-04-01 | Added, summary |
| `letter-height-2018` | checklist | Rule 7(2) and (3), Table-I | G.S.R. 629(E), p. 11 | 2018-01-01 | Added, summary |
| `display-panel` | checklist | Rule 8(1) | G.S.R. 202(E), p. 48 | 2011-04-01 | Added, summary |
| `legibility` | checklist | Rule 9(1) and (2) | G.S.R. 202(E), p. 49 | 2011-04-01 | Added |
| `outer-container` | checklist | Rule 9(3) | G.S.R. 202(E), p. 49 | 2011-04-01 | Added |
| `language` | checklist | Rule 9(4) | G.S.R. 202(E), p. 50 | 2011-04-01 | Added |
| `stickers` | checklist | Rule 6(3) | G.S.R. 202(E), p. 46 | 2011-04-01 | Added |
| `imported-label` | checklist | Rule 6(9) | G.S.R. 385(E), p. 4 | 2015-05-14 | Added |
| `dimensions` | checklist | Rule 6(1)(f); see also Rules 14 to 17 | G.S.R. 202(E), p. 44 | 2011-04-01 | Added |
| `quantity-unit-choice` | checklist | Rule 12(2), Fourth Schedule | G.S.R. 202(E), p. 52 | 2011-04-01 | Added |
| `edible-oil-weight` | checklist | Fourth Schedule, item 11 | G.S.R. 722(E), p. 5 | 2023-10-06 | Added |
| `units-by-size` | checklist | Rule 13(2) and (3) | G.S.R. 202(E), p. 53-55 | 2011-04-01 | Added, summary |
| `no-dozens` | checklist | Rule 13(4) | G.S.R. 202(E), p. 55 | 2011-04-01 | Added |
| `number-word` | checklist | Rule 13(5)(ii) | G.S.R. 779(E), p. 3 | 2024-01-01 | Added |
| `multi-piece-quantity` | checklist | Rule 13(6) | G.S.R. 385(E), p. 5 | 2015-05-14 | Added |
| `promotional-group` | checklist | Rule 5(2) | G.S.R. 427(E), p. 6 | 2012-06-05 | Added |
| `promotional-group-2024` | checklist | Rule 4(2) | G.S.R. 779(E), p. 3 | 2024-01-01 | Added |
| `price-not-altered` | checklist | Rule 18(2) and (5) | G.S.R. 202(E), p. 57-58 | 2011-04-01 | Added |
| `dual-price` | checklist | Rule 18(2A) | G.S.R. 629(E), p. 12 | 2018-01-01 | Added |
| `gm-marking` | checklist | Rule 6(7) | G.S.R. 427(E), p. 6 | 2013-01-01 | Added |
| `exempt-fast-food` | checklist | Rule 26(b) | G.S.R. 202(E), p. 68 | 2011-04-01 | Added |
| `exempt-drugs` | checklist | Rule 26(c) | G.S.R. 202(E), p. 68 | 2011-04-01 | Added |
| `exempt-drugs-2018` | checklist | Rule 26(c) | G.S.R. 629(E), p. 13 | 2018-01-01 | Added |
| `exempt-thread` | checklist | Rule 26(e) | G.S.R. 870(E), p. 2 | 2014-12-04 | Added |
| `exempt-loose-ecommerce` | checklist | Rule 26(g) | G.S.R. 722(E), p. 4-5 | 2023-10-06 | Added |
| `ecommerce-declarations` | checklist | Rule 6(10) | G.S.R. 629(E), p. 10 | 2018-01-01 | Added |
| `wholesale-package` | checklist | Rule 24 | G.S.R. 202(E), p. 67 | 2011-04-01 | Added |
| `registration` | checklist | Rule 27 | G.S.R. 202(E), p. 68 | 2011-04-01 | Added |
| `when-packed` | checklist | Rule 11(2) to (4) | G.S.R. 202(E), p. 51-52 | 2011-04-01 | Added, summary |
| `multi-unit-commodity` | checklist | Rule 6(5) | G.S.R. 202(E), p. 46 | 2011-04-01 | Added |
| `exempt-farm-produce` | checklist | Rule 26(d) | G.S.R. 202(E), p. 68 | 2011-04-01 to before 2018-01-01 | Added |

## Sources checked

- The Department of Consumer Affairs index at [consumeraffairs.gov.in](https://consumeraffairs.gov.in/pages/legal-metrology-act) lists Packaged Commodities amendments up to the Fourth Amendment Rules, 2026 (21 September 2026). No later amendment was listed.
- 39 documents on that index with "Packaged Commodities" in the title were downloaded. The files behind all 21 citations of version 3 have the same SHA-256 as the downloads, and each quoted requirement's words appear on the cited page.
- Pages with a text layer were read from it; scanned pages were read with local OCR or viewed. 25 pages had neither an English text layer nor OCR. They are Hindi halves of bilingual notifications, plus two one-page advisories that were viewed. The Hindi text was not compared with the English. The pages cited by new entries were viewed as images.
- Not checked: state enforcement rules, sector laws (food, drugs, medical devices, excise, customs), court decisions, and whether each PDF on the Department's site equals the e-Gazette copy.

## Version 4 (28 December 2026)

Version 4 (`apps/backend/app/legal/gazette_review_v4.json`). Versions 2 and 3 and the earlier research catalogue are unchanged, so stored assessments keep their meaning.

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
| Gazette catalogue v5 | `apps/backend/app/legal/gazette_review_v5.json` | 69 entries | Yes: activated by a fresh demo |
| Gazette catalogue v4 | `apps/backend/app/legal/gazette_review_v4.json` | 26 entries | Only for stored assessments or a database that already uses it |
| Gazette catalogue v3 and v2 | `gazette_review.json`, `gazette_review_v2.json` | 21 and 11 | Only for stored assessments or explicit activation |
| Research draft | `docs/legal/uq-001-uq-002/draft-ruleset-v1/rules.json` | 64 records | Only if activated with `--provisional-review`; demos used it until now. 37 of its 43 obligations have no effective date |
| Built-in evaluator | `apps/backend/app/services/workflow.py` | 9 fields and 2 date flags | Yes: the database default until another version is activated |
| Remediation catalogue | `apps/backend/app/legal/remediation_review_v1.json` | 77 obligations | Only with `REMEDIATION_REVIEW_ENABLED` |
| AI text corpus | `services/ai-ocr/legal_metrology_rules.md` | 32 headings | Loaded by the AI service; only `/ai/analyze` uses it, which the portal does not call. Effective dates are placeholders |
| AI rule engine | `services/ai-ocr/ai/services/rules/` | 3 presence checks | Same: not used by the portal |
| Phase 10C and 10D catalogues | `docs/legal/PHASE_10C_*`, `PHASE_10D_*` | 42 and 77 | Review scripts only |

## Duplicates and contradictions

- The same Rule 6 declaration duties appear in five places (v4, the research draft, the built-in evaluator, the AI corpus and the Phase 10 catalogues) with different dates and wording. Only v5 should be maintained.
- G.S.R. 418(E) was dated 29 May 2026 in Gazette catalogues v2 and v3, and 1 June 2026 in the built-in evaluator and the research draft.
- The built-in evaluator cites no rule for the expiry date field, although Rule 6(1)(da) exists.
- The AI corpus called itself a "Verified Source Corpus". Its title now says it is an unverified transcription.

## Still needs a lawyer

1. **Commencement of the 2021 amendments (G.S.R. 779(E)).** G.S.R. 226(E) says it moves 779's date by amending rule 1(2) of the **2011 Rules**, replacing "1st day of April, 2022". That rule reads 1 April 2011. Later notices move only the date of the 2022 Rules. The catalogue uses 1 January 2024; 1 April 2022 is the other reading. 226 also bars prosecution for early compliance from 1 April 2022. Affects the retail date, price wording, items sold by number and grouped packages.
2. **Cosmetics dot.** From 21 September 2026 the dot sits in Rule 6(4A), which begins "Nothing in this rule shall preclude". Rule 6(8), which required it, was omitted. Is the dot still compulsory under any rule?
3. **Ice cream units (Fourth Schedule, item 15).** G.S.R. 427(E) made it "weight or volume" in June 2012. G.S.R. 784(E), in force 1 July 2012, then replaces "volume" with "weight".
4. **PIN code.** Rule 10(1) Explanation 1 names the PIN code "in any other case". Is it required for a factory or registered office address?
5. **Price wording.** Since G.S.R. 779(E) removed the worded examples, is any particular wording beyond "clearly indicate" required?
6. **Scope of each rule for a given package.** Food, cosmetics, drugs, medical devices, electronics, garments and imported goods change which rules apply. The system does not decide this.
7. **Departmental advisories, which are not rules:** the 6 March 2023 advisory says agricultural farm produce up to 50 kg is covered, although Rule 3(a) excludes packages above 25 kg. The 10 July 2023 advisory recalls that medical devices declared as drugs get no exemption under Rule 26(c).
8. **Which date chooses the version?** The catalogue applies the entries in force on the **inspection date**. The law may turn on the date of manufacture or packing instead. This decides every changeover, for example the cosmetics dot, the price wording and the pan masala proviso.
9. **Not encoded** (no catalogue entry of their own). Of Rules 2 to 18: the definitions in Rule 2; 4(1) beyond the value checks; 6(1)(g) and its provisos (bidi, incense sticks, some gas cylinders, leftover packing material); 6(4); 7(1) and the area calculation in 7(4); 8(2); the provisos to 10(1) (very small packages; the Indian packer's address on imports packed in India); 10(2) (corporate name); 12(1), 12(3), 12(4), 12(5) and 12(7); 13(1) and the Rule 13(5) symbol forms; 18(1), 18(1A), 18(3), 18(4), 18(6), 18(7) and 18(8). Elsewhere: Rules 19 to 23 (inspection and error testing), 25 (export packages), the one-year QR code provisos of G.S.R. 577(E), the First and Fifth to Ninth Schedules, the rest of the Fourth Schedule's per-commodity units, the standard quantities of the omitted Second Schedule for past inspections, the Legal Metrology Act and all state enforcement rules.
10. **Approval.** Every entry needs a qualified reviewer's sign-off before anyone relies on it.

The earlier question on the Rule 26(a) provisos is answered: G.S.R. 385(E) inserted a tobacco proviso from 1 January 2016, which is the "first proviso" that G.S.R. 881(E) refers to.
