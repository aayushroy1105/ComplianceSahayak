import pytest
from services.classification.product_classifier import ProductClassifier
from services.classification.context_classifier import ContextClassifier
from schemas.base import Declaration

def test_product_food():
    classifier = ProductClassifier()
    blocks = [{"text": "ingredients: wheat, sugar, edible fat"}]
    product = classifier.classify([], blocks)
    assert product.product_category == "FOOD"
    assert product.classification_confidence > 0.0
    assert "keyword:ingredients" in product.signals
    assert product.classification_method == "HEURISTIC"

def test_product_conflict():
    classifier = ProductClassifier()
    # Both food and cosmetic strong signals
    blocks = [{"text": "ingredients nutritional cosmetic skin cream"}]
    product = classifier.classify([], blocks)
    assert product.product_category == "UNKNOWN"
    assert product.classification_confidence == 0.0
    assert "conflict:multiple_strong_signals" in product.signals

def test_product_unknown():
    classifier = ProductClassifier()
    blocks = [{"text": "random stuff without any markers"}]
    product = classifier.classify([], blocks)
    assert product.product_category == "UNKNOWN"
    assert product.classification_confidence == 0.0
    assert len(product.signals) == 0

def test_context_mrp_weak_signal():
    classifier = ContextClassifier()
    decls = [Declaration(field_name="MRP", extraction_status="FOUND", confidence=0.9)]
    context = classifier.classify(decls, [{"text": "MRP Rs 100"}])
    # A single MRP signal cannot determine the package context.
    assert context.package_context == "UNKNOWN"
    assert context.context_confidence == 0.0
    assert context.relevant_metadata["mrp_signal"] is True

def test_context_ambiguous_wholesale():
    classifier = ContextClassifier()
    decls = [Declaration(field_name="MRP", extraction_status="FOUND", confidence=0.9)]
    context = classifier.classify(decls, [{"text": "MRP Rs 100 not for retail sale wholesale pack"}])
    # Wholesale string overrides MRP retail signal completely
    assert context.package_context == "WHOLESALE"
    assert context.context_confidence > 0.0

def test_context_importer_weak():
    classifier = ContextClassifier()
    decls = [Declaration(field_name="IMPORTER", extraction_status="FOUND", confidence=0.9)]
    context = classifier.classify(decls, [{"text": "Imported by XYZ"}])
    # Importer alone is score 1.0 -> UNKNOWN
    assert context.package_context == "UNKNOWN"
    assert context.relevant_metadata["importer_signal"] is True

def test_context_imported_strong():
    classifier = ContextClassifier()
    decls = [
        Declaration(field_name="COUNTRY_OF_ORIGIN", extraction_status="FOUND", normalized_value="China", confidence=0.9),
        Declaration(field_name="IMPORTER", extraction_status="FOUND", confidence=0.9)
    ]
    context = classifier.classify(decls, [{"text": "Imported by XYZ"}])
    # Importer + COO(China) = 2.0 -> IMPORTED
    assert context.package_context == "IMPORTED"
    assert context.context_confidence == 0.9

def test_context_unknown():
    classifier = ContextClassifier()
    context = classifier.classify([], [{"text": "plain box"}])
    assert context.package_context == "UNKNOWN"
    assert context.context_confidence == 0.0


def test_product_substrings_do_not_supply_category_evidence():
    product = ProductClassifier().classify([], [{"text": "packaging with no category markers"}])
    assert product.product_category == "UNKNOWN"
    assert "keyword:ac" not in product.signals


def test_consumer_care_label_does_not_corroborate_retail_context():
    declarations = [Declaration(field_name="MRP", extraction_status="FOUND", confidence=0.9)]
    context = ContextClassifier().classify(declarations, [{"text": "MRP Rs 100. Consumer care: 1800123456"}])
    assert context.package_context == "UNKNOWN"


def test_earphone_title_resolves_floor_model_tie():
    classifier = ProductClassifier()
    blocks = [{"text": "6th Floor Model BHR1"}]
    title = Declaration(field_name="PRODUCT_NAME", raw_value="xiaomi Type-C Earphones 1",
                        extraction_status="FOUND", confidence=0.95)
    product = classifier.classify([title], blocks)
    assert product.product_category == "ELECTRONICS"
    assert "product_name:electronics_accessory" in product.signals
    assert classifier.classify([], blocks).product_category == "UNKNOWN"
