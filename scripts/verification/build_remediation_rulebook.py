"""Build the immutable, non-decision-grade remediation review rulebook."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]
LEGAL = ROOT / "docs/legal"
OUTPUT = ROOT / "apps/backend/app/legal/remediation_review_v1.json"
EVALUATOR = ROOT / "apps/backend/app/services/remediation_review.py"


def rule(basis, scope, checks, *, effect="requirement", track="package"):
    return dict(date_basis=basis, scope={key: True for key in scope.split()},
                checks=checks, effect=effect, track=track)


def any_of(*items):
    return {"any": items}


def all_of(*items):
    return {"all": items}


def when(key, passed, otherwise=None):
    return {"when": [key, passed, otherwise]}


def date_order(start, end, *, days=None, months=None):
    return {"date_order": [start, end, days, months]}


def same(left, right):
    return {"same": [left, right]}


def from_date(start, after, before):
    return {"from_date": [start, after, before]}


def at_most(key, unit, maximum):
    return {"at_most": [key, unit, maximum]}


def cosmetic_amount(mass, volume):
    return when("cosmetic_liquid", at_most("net_content", "ml", volume),
                all_of("cosmetic_solid_or_semisolid", at_most("net_content", "g", mass)))


RETAIL = "pcr_retail_event"
COSMETIC = "cosmetic_supply_event"
FOOD = "food_labelling_event"
FILING = "filing_event"
ELECTRONIC = "chapter_ii_applies electronic_product"
QR = "printed_scan_instruction"

PREDICATES = {
    "electronics-party": rule(RETAIL, ELECTRONIC, {
        "printed-name": "printed_responsible_party_name",
        "address-channel": any_of("printed_party_address_and_details", all_of(QR, "qr_party_address_and_details")),
    }),
    "electronics-name": rule(RETAIL, ELECTRONIC, {
        "name-channel": any_of("printed_generic_name", all_of(QR, "qr_generic_name")),
        "each-product": when("multiple_products", any_of("printed_each_product_name_and_quantity",
                                                          all_of(QR, "qr_each_product_name_and_quantity"))),
    }),
    "electronics-contact": rule(RETAIL, ELECTRONIC, {
        "printed-phone": "printed_complaints_phone",
        "printed-email": "printed_complaints_email",
        "other-details": any_of("printed_other_complaints_details", all_of(QR, "qr_other_complaints_details")),
    }),
    "electronics-size-qr": rule(RETAIL, ELECTRONIC + " dimensions_declaration_required", {
        "dimensions-channel": any_of("printed_dimensions_match_measurement", all_of(QR, "qr_dimensions_match_measurement")),
    }),
    "garment-scope": rule(RETAIL, "garment_or_hosiery finished loose_or_open consumer_can_inspect", {
        "identity": "printed_garment_party_and_address",
        "origin": when("imported", "printed_origin_or_manufacture"),
        "contact-phone": "printed_complaints_phone",
        "contact-email": "printed_complaints_email",
        "size": from_date("2024-01-01", "printed_metric_size",
                          all_of("printed_recognisable_size", "printed_metric_size")),
        "mrp": "printed_tax_inclusive_inr_mrp",
        "online": when("sold_online", "listing_garment_details"),
    }),
    "warranty-spares": rule(RETAIL, "spare_or_accessory", {
        "warranty": "warranty_servicing_use", "no-end-sale": "not_sold_to_end_customer",
    }, effect="exemption"),
    "electronics-manufacture-date": rule(RETAIL, "chapter_ii_applies electronic_product_or_part", {
        "date": any_of("printed_legible_manufacture_month_year",
                       when("spare_or_accessory", all_of("warranty_servicing_use", "not_sold_to_end_customer"), False)),
    }),
    "grouped-package-unit-price": rule(RETAIL, "chapter_ii_applies", {
        "qualifying-package": any_of("defined_combination_package", "defined_group_package", "defined_multi_piece_package"),
    }, effect="exemption"),
    "retail-product-name": rule(RETAIL, "chapter_ii_applies", {
        "generic-name": from_date("2023-06-23", when("electronic_product",
                                  any_of("printed_generic_name", all_of(QR, "qr_generic_name")),
                                  "printed_generic_name"), "printed_generic_name"),
        "each-product": when("multiple_products", from_date("2023-06-23", when("electronic_product",
                             any_of("printed_each_product_name_and_quantity", all_of(QR, "qr_each_product_name_and_quantity")),
                             "printed_each_product_name_and_quantity"), "printed_each_product_name_and_quantity")),
    }),
    "retail-origin": rule(RETAIL, "chapter_ii_applies imported", {"origin": "printed_origin_manufacture_or_assembly"}),
    "outer-inner-declarations": rule(RETAIL, "chapter_ii_applies nested_package", {
        "outer-coverage": "outer_pcr_declarations_complete", "unit-sale": "inner_units_not_sold_separately",
    }, effect="exemption"),
    "pan-masala-small-pack": rule(RETAIL, "pan_masala", {
        "carve-out": True,
    }, effect="carve_out"),
    "cosmetic-import-registration": rule(COSMETIC, "cosmetic imported marketed_in_india cosmetic_unit_pack", {
        "prefix": {"one_of": ["printed_registration_prefix", ["RC", "RC No", "Reg. Cert. No"]]},
        "number": same("printed_registration_number", "certificate_registration_number"),
        "importer-name": same("printed_importer_name", "certificate_importer_name"),
        "importer-address": same("printed_importer_address", "certificate_importer_address"),
    }),
    "export-domestic-sale": rule(RETAIL, "export_pack sold_in_india", {
        "re-entry": all_of(any_of("manufacturer_or_packer_repacked", "manufacturer_or_packer_relabelled"),
                           "domestic_chapter_ii_declarations_complete"),
    }),
    "cosmetic-place-of-manufacture": rule(COSMETIC, "cosmetic", {
        "contents": cosmetic_amount(30, 60),
        "space": "full_address_cannot_fit",
        "name": "printed_manufacturer_name",
        "principal-place": "printed_principal_place_of_manufacture",
        "pin": "printed_manufacture_pin",
    }, effect="exemption"),
    "food-nonretail-label": rule(FOOD, "food nonretail_container", {
        "10.1": when("unlabelable_food_transport_unit",
                     "document_traceable_reg10_1_all_foods",
                     any_of("accessible_inner_reg10_1_all_foods", all_of(
                         "outer_food_names_all", "outer_fssai_logo_and_licence_all",
                         when("food_safety_dates_or_storage_required", "outer_required_dates_and_storage_all"),
                         "outer_lot_batch_or_code_all", "outer_manufacturer_or_packer_name_address_all",
                         when("imported_food_in_container", "outer_imported_food_origins_all")))),
    }),
    "food-nonretail-alternative-docs": rule(FOOD, "food nonretail_container", {
        "10.2": when("unlabelable_food_transport_unit", "document_traceable_reg10_2_all_foods",
                     all_of(*(any_of(f"label_{field}", f"document_traceable_{field}") for field in
                              ("ingredients", "veg_status", "net_quantity")))),
    }),
    "food-sweetener-warning": rule(FOOD, "food covered_sweetener_combination", {
        "table-1.3-serial-3-iv": when("sweetener_table_1_3_serial_3_applies", "printed_sweetener_warning_matches"),
        "table-1.4-serial-1-iv": when("sweetener_table_1_4_serial_1_applies", "printed_sweetener_warning_matches"),
    }),
    "dpco-price-list-evidence": rule(FILING, "dpco_manufacturer price_fixation_or_revision", {
        "24.3": all_of("document_form_v_or_vi_sent_to_controllers_and_government", "document_references_price_order"),
        "24.1-relief": when("dpco_dissemination_relief_claimed", all_of(
            date_order("document_price_notification_date", "document_price_list_circulation_date", days=14),
            date_order("document_price_notification_date", "document_second_national_ad_date", days=14),
            "document_forms_v_or_vi_reflect_revision", "document_homepage_revision_and_mrp",
            "document_batch_production_and_distribution_stock")),
    }, track="administrative"),
    "dpco-records": rule(FILING, "dpco_manufacturer", {
        "seven-financial-years": {"fiscal_years": ["document_sales_record_start", "filing_event"]},
        "record-subject-and-order": all_of("document_sales_inventory_complete", "document_records_in_good_order"),
        "proceedings": when("dpco_proceeding_open", "document_proceeding_records_retained"),
    }, track="administrative"),
    "dpco-launch-form": rule(FILING, "dpco_other_existing_manufacturer same_new_drug launched_within_12_months", {
        "form": all_of("document_form_ia_formulation", "document_form_ia_manufacturer_or_importer",
                       when("marketing_company_exists", "document_form_ia_marketing_company"),
                       "document_form_ia_approved_composition", "document_form_ia_launch_date_matches"),
        "filing-within-month": date_order("document_dpco_launch_date", "document_form_ia_filed_date", months=1),
    }, track="administrative"),
    "registry-2026": rule(FILING, "pcr_regulated_registrant", {
        "director": when("registrant_is_company", "document_responsible_director_recorded"),
        "update": when("registry_particulars_changed", "document_registry_annual_update"),
        "validity": "document_registry_certificate_not_cancelled",
    }, track="administrative"),
    "online-loose-commodities": rule("listing_event", "loose_or_open sold_online consumer_knows_type_and_quantity", {
        "party": "printed_loose_goods_party_and_address",
        "origin": when("imported", "printed_origin_or_manufacture"),
        "mrp": "printed_tax_inclusive_inr_mrp",
        "contact-phone": "printed_complaints_phone",
        "contact-email": "printed_complaints_email",
    }),
    "edible-oil-dual-unit-text": rule(RETAIL, "fourth_schedule_11_oil_or_fat", {
        "basis": any_of("printed_net_weight", "printed_net_volume"),
        "additional-weight": when("printed_net_volume", "printed_net_weight"),
    }),
}

# Bounded branches of interpretation-led entries keep the review question visible.
INTERPRETATION_BRANCHES = {
    "cosmetic-mark": rule(COSMETIC, "cosmetic", {
        "observed-placement": "printed_cosmetic_dot_on_principal_display",
        "observed-colour-and-origin": when("composition_is_vegetarian", "printed_green_dot", "printed_red_or_brown_dot"),
    }),
    "retail-perishable-date": rule(RETAIL, "chapter_ii_applies food", {
        "explicit-date": any_of("printed_best_before_full_date", "printed_use_by_full_date"),
        "parallel-requirement": "separate_law_has_date_requirement",
    }),
    "chapter-ii-exclusions-2017": rule(RETAIL, "", {
        "within-general-threshold": any_of(at_most("net_content", "g", 25000), at_most("net_content", "ml", 25000)),
        "named-bag-boundary": when("qualified_named_bag", at_most("net_content", "g", 50000)),
        "direct-supply": when("institutional_or_industrial_buyer", "document_direct_supply"),
    }),
    "pan-masala-material": rule(FOOD, "pan_masala", {"plastic-identified": "document_plastic_material_identified"}),
    "fast-food-restaurant": rule(RETAIL, "fast_food", {
        "named-venues": any_of("packed_by_restaurant", "packed_by_hotel"),
    }),
    "device-declaration": rule(RETAIL, "medical_device", {
        "separate-licence": "document_medical_device_class_and_licence",
    }),
    "cosmetic-expiry-declaration": rule(COSMETIC, "cosmetic", {
        "express-date": any_of("printed_use_before_date", "printed_expiry_month_and_year"),
    }),
    "cosmetic-quantity-small": rule(COSMETIC, "cosmetic", {
        "named-product": all_of({"one_of": ["cosmetic_kind", ["perfume", "toilet water"]]},
                                at_most("net_content", "ml", 60)),
        "solid": when("cosmetic_solid_or_semisolid", at_most("net_content", "g", 30)),
    }),
    "food-raw-minimally-processed": rule(FOOD, "food", {"single-ingredient": "document_food_is_single_ingredient"}),
    "food-supplements-dietary-use": rule(FOOD, "food_supplement_nutraceutical_or_fsdu", {
        "express-forms": {"one_of": ["food_physical_form", ["tablet", "pill", "capsule"]]},
        "energy": "document_insignificant_energy_contribution",
    }),
    "food-logo-small-area": rule(FOOD, "food", {
        "area": at_most("total_package_surface", "cm2", 100),
        "outer": when("defined_multi_piece_package", "outer_food_logo_visible"),
    }),
    "food-nonretail-identifier": rule(FOOD, "food nonretail_container", {
        "literal-mark": {"one_of": ["printed_nonretail_statement", [
            "NON-RETAIL CONTAINER", "NON-RETAIL CONTAINER - NOT FOR DIRECT SALE TO CONSUMER"]]},
    }),
    "food-nonretail-legibility": rule(FOOD, "food nonretail_container", {
        "print": all_of("printed_ordinary_handling_accessible", "printed_label_readily_legible",
                        "printed_label_prominent", "printed_label_tamper_evident"),
    }),
    "food-pan-masala-ad": rule("advertising_event", "pan_masala", {
        "warning-observation": any_of("document_ad_warning_legible", "document_ad_warning_audible"),
    }, track="advertising"),
    "food-sweetener-repeat": rule(FOOD, "food covered_sweetener_combination", {
        "warning-retained": "printed_sweetener_warning_matches",
        "instances": "document_same_disclosure_is_repeated",
    }),
}

HISTORY = {
    "original-retail-date": {"track": "historical", "basis": RETAIL},
    "original-chapter-ii-exclusions": {"track": "historical", "basis": RETAIL},
    "historic-small-package": {"track": "historical", "basis": RETAIL,
                               "note": "Original wording snapshot. Later provisos and end date require review."},
    "food-omit-prior-entry": {"track": "amendment", "basis": FOOD,
                             "note": "Omission from 1 July 2027. Identify the operative predecessor before comparison."},
    "device-udi": {"track": "historical", "basis": None,
                   "superseded_before_start": True, "replacement": "device-udi-appointed"},
    "jan-legal-metrology-enforcement": {"track": "administrative", "basis": "enforcement_event"},
    "act-packaged-declarations": {"track": "routing", "basis": RETAIL,
                                  "note": "Apply independently scoped subordinate rules."},
}


def build():
    ledger = LEGAL / "PHASE_10D_SOURCE_TO_RULE_LEDGER.json"
    supplement = (LEGAL / "REMEDIATION_SOURCE_LEDGER.json").read_bytes()
    inherited = LEGAL / "PHASE_10D_OBLIGATION_CATALOGUE.json"
    gap = ROOT / "docs/project/PHASE_10D_FINAL_GAP_ANALYSIS.md"
    codes = dict(re.findall(r"^\| `([^`]+)`[^\n]+?\| ([ERHS])\.", gap.read_text(), re.M))
    catalogue = json.loads(inherited.read_bytes())
    digest = sha256(ledger.read_bytes()).hexdigest()
    if digest != catalogue["ledger_sha256"]:
        raise ValueError("Inherited source ledger hash mismatch")
    updates = json.loads(supplement)
    if updates["base_ledger_sha256"] != digest:
        raise ValueError("Remediation supplement references a different ledger")
    for source in updates["source_updates"].values():
        if "path" in source and sha256((ROOT / source["path"]).read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError(f'Remediation source hash mismatch: {source["path"]}')
    if Counter(codes.values()) != {"E": 24, "R": 15, "H": 7, "S": 26}:
        raise ValueError("Unexpected gap analysis counts")
    if PREDICATES.keys() != {key for key, code in codes.items() if code == "E"}:
        raise ValueError("Bounded implementation IDs differ from the gap analysis")
    if INTERPRETATION_BRANCHES.keys() != {key for key, code in codes.items() if code == "R"}:
        raise ValueError("Interpretation branch IDs differ from the gap analysis")
    if HISTORY.keys() != {key for key, code in codes.items() if code == "H"}:
        raise ValueError("Historical and routing IDs differ from the gap analysis")
    for item in catalogue["obligations"]:
        key = item["id"]
        item["audit_code"] = codes.get(key, "INHERITED_EXECUTABLE")
        item["bounded_rule"] = PREDICATES.get(key) or INTERPRETATION_BRANCHES.get(key)
        item["history"] = HISTORY.get(key)
        item["verification"] = {
            "source_identified": True,
            "stable_source_digest": item["citation"]["source_sha256"],
            "exact_provision_and_scope_reconciled": False,
            "candidate_predicate": "BOUNDED" if item["bounded_rule"] or item["rule"] else "NONE",
            "qualified_approval": False,
        }
        if key in {"retail-product-name", "food-sweetener-warning", "dpco-launch-form"}:
            item["companion_citations"] = {
                "retail-product-name": "PCR-08 pp. 2–3, Rule 6(1)(b) electronic proviso",
                "food-sweetener-warning": "FSSAI-LABEL-2026 p. 7, Schedule II paragraph 1(3) and (4)",
                "dpco-launch-form": "DPCO-2026 p. 5, paragraph 15(2)",
            }[key]
    catalogue.update(version="remediation-review-v1", ledger_sha256=digest,
                     source_supplement_sha256=sha256(supplement).hexdigest(),
                     evaluator_sha256=sha256(EVALUATOR.read_bytes()).hexdigest(),
                     inherited_catalogue_sha256=sha256(inherited.read_bytes()).hexdigest())
    return json.dumps(catalogue, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    if parser.parse_args().check:
        if OUTPUT.read_text() != build():
            raise SystemExit("Bundled remediation rulebook differs from its source")
    else:
        OUTPUT.write_text(build())
