import re
from typing import List, Dict, Any
from schemas.base import Declaration, Product
from services.extraction.parsers.product_name_parser import pick_product_name_from_blocks

class ProductClassifier:
    """
    Heuristic-based Product Classifier.
    Designed to be a drop-in replacement for a future ML model.
    """
    TAXONOMY = [
        "FOOD", "COSMETIC", "HOUSEHOLD", "GARMENT", 
        "ELECTRONICS", "GENERAL_COMMODITY", "UNKNOWN"
    ]
    
    KEYWORD_MAP = {
        "FOOD": ["fssai", "ingredients", "nutritional", "kcal", "protein", "carbohydrate", "sugar", "fat", "edible", "snack", "food", "beverage"],
        "COSMETIC": ["skin", "hair", "face", "cosmetic", "external use only", "cream", "lotion", "shampoo", "soap", "fragrance"],
        "HOUSEHOLD": ["detergent", "cleaner", "wash", "floor", "toilet", "household", "surface", "disinfectant"],
        "GARMENT": ["cotton", "polyester", "size", "wash care", "apparel", "shirt", "trouser", "garment", "woven", "knit", "fabric"],
        "ELECTRONICS": ["voltage", "watt", "hz", "electronic", "appliance", "warranty", "model", "serial", "ac", "dc", "battery"]
    }

    ELECTRONICS_TITLE = re.compile(r"\b(?:earphones?|headphones?|earbuds?|headsets?)\b", re.IGNORECASE)

    def classify(self, declarations: List[Declaration], ocr_blocks: List[Dict[str, Any]]) -> Product:
        scores = {category: 0.0 for category in self.TAXONOMY if category != "UNKNOWN"}
        found_signals = []
        
        # Build a unified text corpus from OCR blocks for keyword searching
        corpus = " ".join([block.get("text", "").lower() for block in ocr_blocks])
        
        # 1. Search raw corpus for keywords
        for category, keywords in self.KEYWORD_MAP.items():
            for kw in keywords:
                if re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", corpus):
                    scores[category] += 1.0
                    found_signals.append(f"keyword:{kw}")
                    
        # 2. Check declarations for specific signals
        product_name = None
        for decl in declarations:
            if decl.field_name == "PRODUCT_NAME" and decl.extraction_status == "FOUND":
                product_name = decl.raw_value
                found_signals.append("decl:PRODUCT_NAME")
                
        # 3. Determine best category and handle conflicts
        # A conflict is when multiple distinct categories have strong scores (>= 2.0)
        strong_categories = [cat for cat, score in scores.items() if score >= 2.0]
        
        best_score = max(scores.values())
        if len(strong_categories) > 1:
            best_category = "UNKNOWN"
            confidence = 0.0
            found_signals.append("conflict:multiple_strong_signals")
        else:
            best_category = "UNKNOWN"
            best_score = 0.0
            
            for category, score in scores.items():
                if score > best_score:
                    best_score = score
                    best_category = category
                    
            confidence = 0.0
            if best_score >= 2.0:
                confidence = 0.90
            elif best_score >= 1.0:
                confidence = 0.60
                
        # Evidence-based fallback for PRODUCT_NAME when not already extracted
        if not product_name and ocr_blocks:
            picked_name, _, picked_reason = pick_product_name_from_blocks(ocr_blocks)
            if picked_name:
                product_name = picked_name
                found_signals.append(f"product_name:{picked_reason or 'credible_title'}")

        if product_name and self.ELECTRONICS_TITLE.search(product_name):
            found_signals.append("product_name:electronics_accessory")
            if not any(category != "ELECTRONICS" for category in strong_categories):
                best_category, confidence = "ELECTRONICS", 0.90
        elif best_category == "HOUSEHOLD" and sum(score == best_score for score in scores.values()) > 1:
            best_category, confidence = "UNKNOWN", 0.0
            found_signals.append("conflict:tied_category_scores")

        return Product(
            product_name=product_name,
            product_category=best_category,
            classification_confidence=confidence,
            signals=found_signals,
            classification_method="HEURISTIC"
        )
