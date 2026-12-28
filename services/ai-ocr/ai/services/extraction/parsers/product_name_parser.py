"""General-purpose Product Name extraction and noise filtering.

Replaces fragile first-non-keyword heuristics with identifier/boilerplate
filtering, explicit label extraction, visual title prominence scoring, and
stacked brand+title header assembly.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from services.extraction.arbitration import Candidate
from services.extraction.document import ImageDocument, TextLine, union_bboxes
from services.extraction.lexicon import (
    match_field_labels,
    detect_leading_label,
    get_field_label_matches,
    is_consumer_sublabel,
    is_non_declaration_label,
    strip_after_label,
)
from services.extraction.parsers.entity_parser import ends_with_corporate_suffix

# Codes like BO-19-000-06-AAACX1645B-22, M2413E1, BHR8929IN, R-41001234
_HYPHEN_CODE_RE = re.compile(r"\b[A-Z0-9]{2,}(?:-[A-Z0-9]{2,}){2,}\b", re.IGNORECASE)
_PAN_OR_REG_CODE_RE = re.compile(r"\b(?:[A-Z]{5}\d{4}[A-Z]|R-\d{6,}|IS\s*\d{4,5})\b", re.IGNORECASE)
_SERIAL_SLASH_RE = re.compile(r"\b\d{4,}/[A-Z0-9]{4,}\b", re.IGNORECASE)
_SINGLE_TOKEN_MODEL_RE = re.compile(r"^(?=.*\d)(?=.*[A-Z])[A-Z0-9\-/]{4,}$")
_URL_EMAIL_RE = re.compile(
    r"(?:@|www\.|https?://|\.(?:com|in|co\.in|org|net|de|fr|eu|ca|uk|co\.uk)(?:/|\b))",
    re.IGNORECASE,
)
_PHONE_LIKE_RE = re.compile(
    r"(?:\+91[\s\-]?|1800[\s\-]?\d{3}|\b(?:1[\s-]?8(?:00|88|77|66|55|44|33)|1800|1860|0800|0808)-[A-Za-z0-9]{3,}\b|\b\d{6,}\b)",
    re.IGNORECASE,
)
_PRICE_OR_SPEC_RE = re.compile(
    r"(?:₹|¥|\b(?:rs\.?|inr|mrp)\s*[:.\-]?\s*\d|\b\d+(?:\.\d+)?\s*(?:microns?|paise)\b|[^\x00-\x7F]\s*\d|\b\d+\.\d{2}\b)",
    re.IGNORECASE,
)
_STANDALONE_QTY_RE = re.compile(
    r"^(?:[e℮]\s*)?\d+(?:[.,]\d+)?\s*(?:mg|ml|cl|g|gm|gms|kg|kgs|l|lt|ltr|fl\.?\s*oz\.?|oz|unit|units|pc|pcs|nos|pair|pairs|set|sets|pack|packs|tablet|tablets|tab|tabs|capsule|capsules)\b\.?(?:\s*[e℮])?$",
    re.IGNORECASE,
)
_QTY_UNIT_WORDS = {
    "mg", "ml", "cl", "g", "gm", "gms", "kg", "kgs", "l", "lt", "ltr", "fl", "oz",
    "unit", "units", "pc", "pcs", "nos", "pair", "pairs", "set", "sets",
    "pack", "packs", "tablet", "tablets", "tab", "tabs", "capsule", "capsules",
}
_QTY_TOKEN_RE = re.compile(
    r"\b(?:[e℮]\s*)?\d+(?:[.,]\d+)?\s*(?:mg|ml|cl|g|gm|gms|kg|kgs|l|lt|ltr|fl\.?\s*oz\.?|oz|unit|units|pc|pcs|nos|pair|pairs|set|sets|pack|packs|tablet|tablets|tab|tabs|capsule|capsules)\b\.?",
    re.IGNORECASE,
)

_BOILERPLATE_PHRASES = (
    "inclusive of all taxes",
    "incl of all taxes",
    "incl. of all taxes",
    "for further information",
    "please go to",
    "visit us at",
    "quality certified",
    "keep out of reach",
    "store in a",
    "store below",
    "store cool",
    "cool and dry",
    "not for retail",
    "not for sale",
    "buyback price",
    "for consumer complaints",
    "customer care",
    "consumer care",
    "month & year",
    "country of origin",
    "made in",
    "imported by",
    "manufactured by",
    "packed by",
    "best before",
    "use before",
    "rinse eyes",
    "avoid contact",
    "reference intake",
    "average adult",
    "seuil de",
    "pensez au tri",
    "a recycler",
    "à recycler",
    "wiederverwenden",
    "recyclen",
    "certified by",
    "ied by sgs",
    "trademark owner",
    "suitable for",
    "for promised results",
    "excluding cap",
    "animal test policy",
    "minimum thickness",
    "registered trademark",
    "available in select",
    "used by professionals",
    "see coding area",
    "see on top",
    "long-lasting lock in water",
    "fastabsorbing",
    "valeurs énergétiques",
    "valeurs energetiques",
    "valeurs nutritionnelles",
    "valeur nutritive",
    "information nutritionnelle",
    "información nutricional",
    "nährwert",
    "valori nutrizionali",
    "voedingswaarde",
    "convient uniquement",
    "special offer",
    "limited edition",
    "not suitable for",
    "marketed by",
    "mfd. by",
    "mfd by",
    "thermally processed",
    "thermallyprocessed",
    "ready to serve",
    "carbonated water",
    "contains fruit",
    "world's no",
    "worlds no",
    "purity guaranteed",
    "super saver",
    "value pack",
    "great value",
    "bar free",
    "barfree",
    "10x cleaning",
    "triple germ",
    "allin",
    "pleasant fragrance",
    "perfume quality",
    "24 hour cavity",
    "calcium boost",
    "eyecomfort",
    "pioneering light",
    "effortless glide",
    "silk safe",
    "world-wide warranty",
    "year warranty",
    "clinical formulations",
    "developed with dermatologists",
    "dermatologist recommended",
    "dermatologist tested",
    "clinically tested",
    "ophthalmologist tested",
    "allergy tested",
    "pediatrician tested",
    "hypoallergenic",
    "defends against",
    "for sensitive skin",
    "normal to combination",
    "images are for illustration",
    "keep your city clean",
    "help support immunity",
    "women entrepreneurs",
    "malt based food",
    "proprietary food",
    "paraben free",
    "no alcohol",
    "no alcoho",
    "0% paraffin",
    "colorants parabens",
    "non-dimmable",
    "fastrelieffrom",
    "nopre-wash",
    "pre-washneeded",
    "pre-wash needed",
    "get2 free",
    "get 2 free",
    "get match",
    "smoother skin",
    "nourishes dry skin",
    "makes skin tone even",
    "exfoliates like a boss",
    "no artificial colours",
    "original count",
    "film protection",
    "advanced spot",
    "anti-bacterial action",
    "the germ fighter",
    "newimproved",
    "new & improved",
    "new look",
    "same great formula",
    "dentist recommended",
    "reduces body tan",
    "clean performance",
    "first character",
    "character(s) of the code",
    "of the code following",
    "world's longest lasting",
    "worlds longest lasting",
    "its active power",
    "active power molecules",
    "healthier-looking",
    "battery experts",
    "more stars",
    "more saving",
    "cut away",
    "tough grease",
    "smart moves",
    "advanced healing formula",
    "cosmetic use only",
    "packaging inside",
    "since 19",
    "we're",
    "shape of this",
    "formule contre",
    "hydrochloric",
)

_ACTIVE_CONC_ONLY_RE = re.compile(
    r"^\d+(?:\.\d+)?%\s*[A-Za-z\s&+\-]+(?:acid|retinol|peptide|niacinamide|vitamin)\s*$",
    re.IGNORECASE,
)
_PROMO_BADGE_LINE_RE = re.compile(
    r"^(?:\d+%\s*(?:extra|free|more|ahorro)\b|"
    r"(?:super\s+saver|value|combo|mega|family|promo)\s*pack\b|"
    r"(?:value|great|ready!?|sixerpack|bar\s*free|barfree|get\s*match|de-?tans?|exfoliates)\b|"
    r"(?:now\s+)?(?:with\s+)?\d+%\s*(?:extra|free|more)\b|"
    r"now\s+at\s+(?:rs\.?|₹)|"
    r"buy\s*\d+\b|get\s*\d*\s*.*\bfree\b|"
    r"(?:world(?:'s)?|ranked|no\.?)\s*1\b|"
    r"\d+%\s*real\b|"
    r"0%\s*[a-z]+|"
    r"(?:new|extra|free|special\s+offer|discover|save\s+water)\b(?:\s+|$|!))",
    re.IGNORECASE,
)
_NUTRITION_UNIT_LINE_RE = re.compile(
    r"\b(?:kcal|kj|kal)\b|\b(?:energy|énergie|glucides|prot[eé]ines|lipides|mati[eè]res\s+grasses)\b",
    re.IGNORECASE,
)
_PAREN_INGREDIENT_RE = re.compile(r"\([^)]+,[^)]+\)")
_STATUTORY_INLINE_EXTRACT_RE = re.compile(
    r"(?:see\s+coding\s+area|coding\s+area|when\s+packed)\s*[:.)\-]?\s*"
    r"([A-Za-z0-9'&\-\s]{4,45}?)\s*(?:\.\s*(?:made\s+in|country|net|pkd|mfd|mrp)|$)",
    re.IGNORECASE,
)
_TRAILING_PACK_QTY_RE = re.compile(
    r"(?:\s*[+&]?\s*(?:[e℮]\s*)?\d+(?:[.,]\d+)?\s*(?:ml|cl|l|lt|ltr|g|gm|gms|kg|kgs|fl\.?\s*oz\.?|oz|mah|w\b(?:\s+fast\s+charge)?)(?:\s*[e℮]|\s*\+\s*\d+\s*g\s*free)?\s*(?:free)?)+$",
    re.IGNORECASE,
)

_ADDRESS_LEGAL_RE = re.compile(
    r"\b(?:pvt\.?\s*ltd|private\s+limited|limited|llp|llc|gmbh|floor|ground\s+floor|"
    r"building|sy\.?\s*no|survey\s+no|industrial\s+area|industrial\s+estate|tech\s+village|indl|"
    r"detergents?|traders|distributors|enterprises|marketing|factory|off\s*nh|nh-\d+|taluka?|tehsil|"
    r"outer\s+ring\s+road|road|street|district|opp\.?|opposite|phase|sector|pincode|"
    r"karnataka|bangalore|bengaluru|hyderabad|mumbai|delhi|chennai|kolkata|pune|jaipur|"
    r"maharashtra|gujarat|haryana|uttarakhand|himachal|punjab|telangana|assam|gurugram|puducherry|"
    r"bhayandar|kolhapur|silvassa|beijing|haidian|india|china)\b",
    re.IGNORECASE,
)

_MODIFIER_CLAIM_PREFIX_RE = re.compile(
    r"^(?:with|for|plus|\+|reduces|helps|improves|fights|protects|prevents|"
    r"contains|enriched|powered|infused|formulated|dermatologically|clinically|"
    r"boost\s+the|deeply\s+cleanse|suitable\s+for|without\s+drying|"
    r"power\s+of\s+\d+|brightening\s+skin|no\s+(?:added|paraben|alcoh\w*|paraffin|silicone|sulfate|sulphate)|"
    r"n-?no\s+alcoh\w*|kills\s+\d|removes\s+(?:up\s+to|tough))\b",
    re.IGNORECASE,
)

_INGREDIENT_LIST_RE = re.compile(
    r"\b(?:water/aqua|aqua|glycerin|glycol|hyaluronate|phenoxyethanol|"
    r"cellulose|xanthan|lecithin|hydroxide|polysorbate|paraben|sulfate|"
    r"propanediol|isosorbide|glucoside|disuccinate|extract)\b",
    re.IGNORECASE,
)

_TITLE_QUALIFIER_RE = re.compile(
    r"^(?:\d{1,3}(?:\.\d+)?%|spf\s*\d+\+?|\d+(?:\.\d+)?\s*(?:%|iu)|pa\++|[A-Za-z]\d{1,3}\+)$",
    re.IGNORECASE,
)

_RECYCLING_RESIN_RE = re.compile(
    r"\b(?:pet|hdpe|ldpe|pp5|cipap|pap\s*\d+|gl\s*\d+|sonstige|pappe|ver(?:bund)?-?|"
    r"recycl\w*|gerecy\w*|plastique|consignes?|bouteille)\b"
    r"|^\s*(?:au\s+tri|pensez|energ)\b|\bplastic\s+in\b",
    re.IGNORECASE,
)

_PRODUCT_CATEGORY_NOUN_RE = re.compile(
    r"\b(?:face\s*wash|facewash|face\s*scrub|scrub|wash|cream|lotion|shampoo|shampooing|conditioner|"
    r"fabric\s+conditioner|fabric\s+softener|softener|foundation|serum|gel|cleanser|skin\s+cleanser|moisturizer|moisturiser|"
    r"body\s*wash|bodywash|shower\s+gel|hand\s*wash|handwash|sanitizer|disinfectant|bleach|"
    r"sun\s*block|sunblock|sunscreen|sun\s*cream|perfume|fragrance|cologne|mist|toner|"
    r"mascara|lipstick|lip\s+balm|eyeliner|kajal|primer|concealer|blush|mouthwash|"
    r"soap|bar|oil|coconut\s+oil|powder|talcum\s+powder|spray|cleaner|toilet\s+cleaner|surface\s+cleaner|"
    r"dishwash|detergent|liquide(?:\s+de\s+rin[cç]age)?|dishwasher(?:\s+pacs?)?|pacs?|iron|steam\s+iron|led|bulb|lamp|ampoule|tube\s+light|torch|flashlight|"
    r"earphones?|earbuds?|headphones?|speakers?|power\s*bank|mouse|batter(?:y|ies|ien)|charger|adapter|cable|toothbrush(?:es)?|"
    r"ceiling\s+fan|fan|mixer\s+grinder|kettle|toaster|flask|water\s+bottle|bottle|thermos|"
    r"tissue|toilet\s+roll|kitchen\s+towel|paper\s+towel|napkin|wipes?|sanitary\s+pad|diaper|razor|trimmer|"
    r"biscuits?|ketchup|tomato\s+ketchup|chips|crisps|water|eau|drink|getr[aä]nk|milchgetr[aä]nk|cola|chocolate|schokolade|coffee|tea|juice|soda|sauce|"
    r"noodles?|pasta|oats|cereal|flour|atta|rice|dal|ghee|butter|cheese|yogurt|curd|paneer|ice\s+cream|candy|gum|mint|"
    r"fard\s+dates?|dates|spread|snacks?|namkeen|bhujia|bakarwadi|twisteez|"
    r"milk|honey|deodorant(?:\s+stick)?|toothpaste|peeling\s+solution|hair\s+food|tablets?|capsules?|"
    r"supplements?|protein|whey|creatine|electrolytes?|"
    # Everyday commodity words.
    r"seeds?|nuts|almonds?|cashews?|raisins|makhana|maida|besan|suji|sooji|rava|poha|sabudana|vermicelli|"
    r"sugar|jaggery|salt|spices?|masala|pickle|papad|jam|vinegar|syrup|squash|beverage|parfum|"
    r"incense|agarbatti|matches|candles?|polish|adhesive|notebooks?|pens?|pencils?)\b",
    re.IGNORECASE,
)

_PROMO_OPENER_RE = re.compile(
    r"^(?:relish|enjoy|experience|discover|taste|savour|savor|indulge|celebrate|"
    r"feel|feels|try|grab|open|tear|peel|reseal|seal|keep|store|serve|shake|mix|blend|"
    r"cook|bake|heat|boil|pour|apply|massage|rinse|wash|use|make|bring|share|"
    r"unlock|unleash|elevate|transform|refresh|revitalize|nourish(?:es)?|pamper|treat|"
    r"crafted|made\s+with|defends|removes|kills|consume|strengthens)\b",
    re.IGNORECASE,
)

_PROMO_PHRASE_RE = re.compile(
    r"\b(?:easy\s+(?:seal|open|tear|pour|peel)|zip\s*lock|resealable|"
    r"keep(?:s)?\s+(?:the\s+)?(?:contents|it|food)?\s*fresh|"
    r"packaged\s+in\s+a\s+protective|goodness\s+of|delightful|delicious|"
    r"every\s+(?:bite|sip|moment|day)|serving\s+suggestion|best\s+served|"
    r"gives\s+protection|lock\s+in\s+water|"
    r"ready[\s-]+to[\s-]+(?:eat|cook|serve|drink)|for\s+(?:your|the\s+whole)\s+family|"
    r"clinical\s+formulations|with\s+integrity|developed\s+with|dermatologist\s+recommended|"
    r"helps\s+restore|protective\s+skin\s+barrier|instant\s+hydration|"
    r"tough\s+stains|super\s+soak|10x\s+cleaning|triple\s+germ|pleasant\s+fragrance|"
    r"perfume\s+quality|pioneering\s+light|eyecomfort|world(?:'s)?\s*no\.?\s*1|"
    r"no\s+added\s+ca[ef]{1,2}eine|thermally\s*processed|no\s+tears|gentle\s+to\s+eyes|"
    r"use[s]?\s+only|energy\s+save|finest\s+potatoes|purity\s+guaranteed|"
    r"since\s+\d{4}|battery\s+experts|more\s+stars|more\s+savings?|longest\s+lasting|"
    r"cut\s+away|tough\s+grease|smart\s+moves|advanced\s+healing\s+formula|"
    r"hot\s+\d+\s+cold|cosmetic\s+use\s+only|ifra|ecocert?|shape\s+of\b|formule\s+contre|\b[gb]eschmack\b)\b|^bye\s+bye\b|\bwe(?:'|\u2019)?re\b",
    re.IGNORECASE,
)

_PROSE_FUNCTION_WORDS = {
    "the", "to", "your", "our", "you", "we", "their", "every", "that",
    "which", "when", "where", "into", "this", "these", "with", "for",
    "from", "of", "at", "before", "after", "in", "on", "or", "is", "are",
    "becomes", "feels", "gives", "may", "cause", "leaving", "below",
    "au", "du", "des", "la", "le", "les", "sur", "dans", "une", "vous",
    "offre", "prend", "soin", "oder", "aus", "mach", "mehr",
}


_SHORT_LOGO_STOPLIST = frozenset({
    "ml", "cl", "dl", "gm", "mg", "kg", "lt", "oz", "ph", "uk", "eu", "us", "in", "no",
    "id", "mr", "dr", "rs", "re", "mi", "ce", "pp", "pe", "uv", "sp", "pa", "pc", "pcs",
    "tb", "ok", "on", "to", "of", "by", "at", "or", "an", "as", "is", "it", "be", "we",
    "go", "do", "so", "up", "hi", "tm", "sm", "ad", "na", "xl", "xs", "a1", "a4", "b1",
    "b2", "b3", "b5", "b6", "c1", "d2", "d3", "e1", "e2", "p1", "p2", "l1", "v1", "v2",
    "new", "for", "the", "and", "all", "one", "top", "max", "pro", "usa", "iso", "mrp",
    "pkd", "mfg", "mfd", "exp", "lot", "net", "qty", "yes", "non", "low", "bio", "eco",
    "spa", "oil", "gel", "bar", "led", "set", "box", "use", "try", "get", "off", "per",
    "day", "two", "six", "ten", "bad", "big", "hot", "dry", "wet", "old", "out", "how",
    "why", "who", "way", "you", "our", "any", "can", "has", "had", "was", "are", "but",
    "not", "now", "see", "buy", "add", "mix", "uoo", "xxx", "value", "free", "great",
})

_PROMO_SINGLE_EXCL_WORDS = frozenset({
    "new!", "free!", "wow!", "great!", "yum!", "save!", "sale!", "best!", "more!",
    "try!", "ready!", "pure!", "fresh!", "hot!", "cool!", "fast!", "easy!", "clean!",
    "super!", "extra!", "value!", "offer!", "hurry!", "stop!", "look!", "wait!",
    "go!", "yes!", "hello!", "enjoy!", "taste!", "love!", "smile!",
})

_PROMO_STANDALONE_VERBS = frozenset({
    "nourishes", "nourishing", "hydrates", "hydrating", "cleanse", "cleanses",
    "cleansing", "protects", "repairs", "brightens", "soothes", "strengthens",
    "refreshes", "exfoliates", "moisturizes", "moisturises", "revitalizes",
})


def _is_short_hero_logo_token(text: str) -> bool:
    """Return True if *text* matches a short 2-3 char/alnum brand wordmark like 'W5', 'ja!', 'Vim', 'Eva'."""
    tok = (text or "").strip(" \t\r\n.,:;-")
    if not tok or " " in tok:
        return False
    low = tok.lower()
    if low in _PROMO_SINGLE_EXCL_WORDS or low.rstrip("!") in _SHORT_LOGO_STOPLIST:
        return False
    return bool(
        re.fullmatch(r"[A-Za-z]\d", tok)
        or re.fullmatch(r"[A-Za-z]{2}!", tok)
        or (tok.isalpha() and len(tok) == 3)
    )


def is_identifier_or_noise(text: str) -> Tuple[bool, Optional[str]]:
    """Return (True, reason) if *text* is a code, URL, address, compliance boilerplate, or OCR noise."""
    if not text or not text.strip():
        return True, "empty"

    stripped = re.sub(r"^[•·*]\s*(.+?)\s*[•·*]$", r"\1", text.strip()).strip()
    low = stripped.lower()
    alpha_chars = re.findall(r"[A-Za-z]", stripped)
    digit_chars = re.findall(r"\d", stripped)

    if len(alpha_chars) < 3 and not re.fullmatch(r"[A-Za-z]\d{1,3}\+", stripped):
        return True, "insufficient_letters"

    if "^" in stripped or "|" in stripped or "~" in stripped or stripped.endswith("?"):
        return True, "promo_symbol_claim"

    # Unbalanced parenthesis fragments (e.g. truncated chemical ingredient clauses or prose split across lines)
    if stripped.count("(") != stripped.count(")"):
        return True, "unbalanced_parenthesis_fragment"

    # Reject pure repeated-letter noise (e.g. "XXX") and duration claim lines (e.g. "48h° | Smoother Skin")
    if re.fullmatch(r"([A-Za-z])\1{2,}", stripped):
        return True, "repeated_letter_noise"
    if re.search(r"\b\d{1,3}\s*hr?s?°?\b", low) and not _PRODUCT_CATEGORY_NOUN_RE.search(stripped):
        return True, "duration_claim"
    if re.search(r"\btechnology\b", low) and not _PRODUCT_CATEGORY_NOUN_RE.search(stripped):
        return True, "feature_technology_callout"

    if _URL_EMAIL_RE.search(stripped):
        return True, "url_or_email"

    if _HYPHEN_CODE_RE.search(stripped) or _PAN_OR_REG_CODE_RE.search(stripped) or _SERIAL_SLASH_RE.search(stripped):
        return True, "compliance_or_lot_code"

    if _PHONE_LIKE_RE.search(stripped):
        return True, "long_numeric_or_phone"

    if _PRICE_OR_SPEC_RE.search(stripped) or _STANDALONE_QTY_RE.match(stripped):
        return True, "price_or_quantity_spec"

    if _QTY_TOKEN_RE.search(stripped):
        stripped_no_qty = _QTY_TOKEN_RE.sub(" ", stripped)
        non_unit_alpha = [
            w for w in re.findall(r"[A-Za-z]{2,}", stripped_no_qty)
            if w.lower() not in _QTY_UNIT_WORDS
        ]
        if len(non_unit_alpha) < 2:
            return True, "quantity_dominant_span"

    words = stripped.split()
    if len(words) == 1:
        tok = words[0].strip(".,;:-")
        if _SINGLE_TOKEN_MODEL_RE.match(tok) and not re.fullmatch(r"[A-Za-z]\d{1,3}\+", tok):
            return True, "alphanumeric_model_or_sku"
        if re.fullmatch(r"[A-Z]{2,}-[A-Z]{5,}", tok):
            return True, "spaceless_promo_claim"
        if len(tok) <= 3 and tok.upper() in {"MI", "ISO", "CE", "ROHS", "PP", "LDPE", "HDPE", "MRP", "SKU", "SN", "UOO"}:
            return True, "short_badge_or_acronym"

    if len(digit_chars) > len(alpha_chars):
        return True, "digit_heavy_code"

    if any(p in low for p in _BOILERPLATE_PHRASES) or re.search(
        r"\b(?:incl\.?|inclusive)\s*of\s+all\s+taxes\b", low
    ):
        return True, "declaration_boilerplate"

    # Reject text belonging to another declaration section or non-product header
    lead = detect_leading_label(stripped)
    if lead is not None and lead.field != "PRODUCT_NAME":
        return True, f"other_declaration_label:{lead.field}"

    other = is_non_declaration_label(stripped)
    if other is not None:
        return True, f"non_declaration_label:{other}"

    if is_consumer_sublabel(stripped) is not None:
        return True, "consumer_sublabel"

    # Address / corporate entity / trailing-number location lines (e.g. "VADAMANGALAM, 8")
    if re.search(r",\s*\d{1,4}\s*$", stripped):
        return True, "address_location_number"
    addr_hits = len(_ADDRESS_LEGAL_RE.findall(stripped))
    if addr_hits >= 2 or (addr_hits >= 1 and ("," in stripped or bool(re.search(r"\b(?:opp\.?|sector|phase|pincode|indl)\b", stripped, re.IGNORECASE)))) or ends_with_corporate_suffix(stripped):
        return True, "company_or_address_line"

    # Promotional standalone exclamations & lot/coding words (allow single stylized brand logos ending in '!')
    is_single_brand_excl = (
        len(words) == 1
        and re.fullmatch(r"[A-Za-z0-9]{2,10}!", stripped) is not None
        and stripped.lower() not in _PROMO_SINGLE_EXCL_WORDS
    )
    if stripped.endswith("!") and not is_single_brand_excl and (len(words) >= 2 or not _PRODUCT_CATEGORY_NOUN_RE.search(stripped)):
        if len(words) >= 3 or not _PRODUCT_CATEGORY_NOUN_RE.search(stripped) or _PROMO_OPENER_RE.search(stripped):
            return True, "promo_exclamation"
    if re.search(r"\b(?:lot\s*no|batch\s*no|mrp|pkd|mfd|mfg)\b", low):
        return True, "coding_or_declaration_token"

    # Reject benefit claims / modifier phrases and comma-separated ingredient lists
    if _MODIFIER_CLAIM_PREFIX_RE.search(stripped):
        return True, "modifier_or_claim_phrase"

    if _ACTIVE_CONC_ONLY_RE.match(stripped) and not _PRODUCT_CATEGORY_NOUN_RE.search(stripped):
        return True, "isolated_active_ingredient_callout"

    if _PROMO_BADGE_LINE_RE.match(stripped) and not _PRODUCT_CATEGORY_NOUN_RE.search(stripped):
        return True, "promo_badge_only"

    if _NUTRITION_UNIT_LINE_RE.search(stripped) and (len(digit_chars) >= 1 or "valeurs" in low or "kal" in low):
        return True, "nutrition_row_or_unit"

    if _PAREN_INGREDIENT_RE.search(stripped) or stripped.count(",") >= 2 or (stripped.count(",") >= 1 and _INGREDIENT_LIST_RE.search(stripped)):
        return True, "ingredient_or_comma_list"

    if _RECYCLING_RESIN_RE.search(stripped) and (len(digit_chars) >= 1 or len(words) <= 4):
        return True, "recycling_resin_code"

    if stripped.count("/") >= 2 and sum(1 for seg in stripped.split("/") if seg.strip() and not re.search(r"\d", seg)) >= 3:
        return True, "multilingual_slash_descriptor"

    # Reject lowercase consonant-only OCR gibberish ("frd sonit") and short fragmented tokens
    if len(words) <= 3 and any(w.islower() and len(w) >= 3 and w.isalpha() and not re.search(r"[aeiouy]", w) for w in words):
        return True, "ocr_gibberish_no_vowel"
    if len(words) >= 2 and len(alpha_chars) <= 4 and all(len(re.findall(r"[A-Za-z]", w)) <= 2 for w in words):
        return True, "fragmented_short_tokens"
    if re.search(r"\.\s+[A-Za-z]{2,}|[a-z]{3,}\.[A-Z][a-z]{2,}", stripped) or stripped[0] in "&*•(":
        if not any(sym in stripped for sym in (".com", "L&G", "&")):
            return True, "mid_sentence_or_bullet_fragment"

    # Sentence periods on 3+ word prose/cross-sell lines, or dangling fragment markers
    if (stripped.endswith(".") and len(words) >= 3) or stripped.endswith(",") or stripped.endswith(":") or stripped.startswith("#") or stripped.startswith("("):
        return True, "incomplete_fragment"

    return False, None


def _line_text_height(line: TextLine) -> float:
    """Compute character-weighted average block height so adjacent badges do not inflate line height."""
    total_weight = 0
    weighted_sum = 0.0
    for b in line.blocks:
        t = b.text.strip()
        if b.has_valid_bbox and t:
            w = len(t)
            weighted_sum += w * b.height
            total_weight += w
    if total_weight > 0:
        return weighted_sum / total_weight
    return line.height


def _is_promotional_tagline(text: str) -> bool:
    """Return True if *text* reads as promotional copy, packaging idiom, or a prose tagline."""
    stripped = (text or "").strip()
    if not stripped:
        return False
    words = stripped.split()
    if len(words) == 1 and stripped.lower() in _PROMO_STANDALONE_VERBS:
        return True
    if stripped.endswith("?"):
        return True
    if re.search(r"\btechnology\b", stripped, re.IGNORECASE) and not _PRODUCT_CATEGORY_NOUN_RE.search(stripped):
        return True
    is_single_brand_excl = (
        len(words) == 1
        and re.fullmatch(r"[A-Za-z0-9]{2,10}!", stripped) is not None
        and stripped.lower() not in _PROMO_SINGLE_EXCL_WORDS
    )
    if stripped.endswith("!") and not is_single_brand_excl and (not _PRODUCT_CATEGORY_NOUN_RE.search(stripped) or len(words) >= 3):
        return True
    if _PROMO_BADGE_LINE_RE.match(stripped) and not _PRODUCT_CATEGORY_NOUN_RE.search(stripped):
        return True
    if len(words) >= 3 and _PROMO_OPENER_RE.search(stripped) and not _PRODUCT_CATEGORY_NOUN_RE.search(stripped):
        return True
    if _PROMO_PHRASE_RE.search(stripped):
        return True
    has_prose_fn = any(w.lower().strip(".,;:!?") in _PROSE_FUNCTION_WORDS for w in words)
    if len(words) >= 2 and all(w.islower() for w in words if w.isalpha()):
        if (len(words) >= 4 and not _PRODUCT_CATEGORY_NOUN_RE.search(stripped)) or has_prose_fn or stripped[-1] in ".,;:!?" or len(stripped) > 28:
            return True
    if stripped[0].islower() and len(words) >= 3 and not _PRODUCT_CATEGORY_NOUN_RE.search(stripped):
        if (len(words) >= 4 or has_prose_fn) and not (len(words) <= 5 and all(w[:1].isupper() or w.isdigit() for w in words[1:])):
            return True
    if len(words) >= 5:
        func_hits = sum(1 for w in words if w.lower().strip(".,;:!?") in _PROSE_FUNCTION_WORDS)
        if func_hits >= 2 and not (len(words) <= 6 and _PRODUCT_CATEGORY_NOUN_RE.search(stripped)):
            return True
    return False


_TRAILING_EDGE_NOISE_RE = re.compile(r"^(?:EA|UOO|XXX|MI|VALUE|GREAT|NEW|FREE)$")


def _dedup_clipped_tokens(tokens: List[str]) -> List[str]:
    """Drop clipped prefix/suffix duplicate tokens (e.g. 'HERSHEY' before \"HERSHEY'S\", repeated 'cleansers')."""
    if len(tokens) <= 1:
        return tokens
    out: List[str] = []
    for tok in tokens:
        al = re.sub(r"[^a-z0-9]", "", tok.lower())
        if len(al) >= 4 and out:
            prev_al = re.sub(r"[^a-z0-9]", "", out[-1].lower())
            if al == prev_al:
                continue
            if len(al) > len(prev_al) >= 4 and (al.startswith(prev_al) or al.endswith(prev_al)) and len(al) - len(prev_al) <= 3:
                out[-1] = tok
                continue
            if len(prev_al) > len(al) >= 4 and (prev_al.startswith(al) or prev_al.endswith(al)) and len(prev_al) - len(al) <= 3:
                continue
        out.append(tok)
    # Remove non-adjacent exact repeats of 4+ char words (keep first occurrence)
    seen_long: set[str] = set()
    final: List[str] = []
    for tok in out:
        al = re.sub(r"[^a-z0-9]", "", tok.lower())
        if len(al) >= 5 and al in seen_long:
            continue
        if len(al) >= 5:
            seen_long.add(al)
        final.append(tok)
    return final


def _line_clean_title_text(line: TextLine) -> str:
    """Trim tiny (<0.45 * max_h) and clipped 1-3 char edge noise blocks on a horizontal title line."""
    blks = [b for b in line.blocks if b.text.strip()]
    if len(blks) >= 2 and not line.is_vertical:
        heights = [b.height for b in blks if b.has_valid_bbox and b.height > 0]
        max_bh = max(heights, default=0.0)
        if max_bh >= 24.0:
            while len(blks) > 1 and (
                (blks[0].has_valid_bbox and blks[0].height < 0.45 * max_bh and (len(blks[0].text.strip()) <= 6 or blks[0].confidence < 0.75))
                or (
                    blks[0].raw_block.get("ocr_pass") == "edge_strip"
                    and len(blks[0].text.strip()) <= 3
                )
                or _TRAILING_EDGE_NOISE_RE.match(blks[0].text.strip())
            ):
                blks = blks[1:]
            while len(blks) > 1 and (
                (blks[-1].has_valid_bbox and blks[-1].height < 0.45 * max_bh and (len(blks[-1].text.strip()) <= 6 or blks[-1].confidence < 0.75 or blks[-1].text.strip().isdigit()))
                or (
                    blks[-1].raw_block.get("ocr_pass") == "edge_strip"
                    and len(blks[-1].text.strip()) <= 3
                )
                or _TRAILING_EDGE_NOISE_RE.match(blks[-1].text.strip())
            ):
                blks = blks[:-1]
        while len(blks) > 1 and _TRAILING_EDGE_NOISE_RE.match(blks[-1].text.strip()):
            blks = blks[:-1]
        while len(blks) > 1 and _TRAILING_EDGE_NOISE_RE.match(blks[0].text.strip()):
            blks = blks[1:]
    return " ".join(b.text.strip() for b in blks).strip() or line.text.strip()


def _clean_product_title(raw_text: str) -> Tuple[str, str]:
    """Return (clean_raw, canonical_normalized_value)."""
    raw = re.sub(r"^[•·*]\s*(.+?)\s*[•·*]$", r"\1", (raw_text or "").strip())
    raw = re.sub(r"\s+", " ", raw).strip(" \t\r\n:;-–—|,.^~°")
    raw = re.sub(r"(?:^|\s)\$(\d+(?:[.,]\d+)?%?)", r" \1", raw).strip()
    raw = re.sub(r"(?:^|\s)-(?=[A-Za-z]{3,}\b)", " ", raw).strip()
    raw = re.sub(r"([A-Za-z]{2,})&([A-Za-z]{2,})", r"\1 & \2", raw)
    raw = re.sub(r"\b(\d+[xX])(MAX|CLEAN)\b", r"\1 \2", raw)
    # Strip bilingual slash translation on single category suffix (e.g. "SHAMPOO/SHAMPOOING" -> "SHAMPOO")
    if "/" in raw and raw.count("/") == 1:
        left_p, right_p = [x.strip() for x in raw.split("/", 1)]
        if left_p and right_p and (
            right_p.lower().startswith(left_p.lower()[:4])
            or left_p.lower().startswith(right_p.lower()[:4])
        ):
            raw = left_p
    # Strip leading net-quantity badge / suffix leaked onto title line (e.g. "1,5L EAU MINERALE", "Coke ORIGINAL 330mle")
    stripped_lead = re.sub(
        r"^(?:[e℮]\s*)?\d+(?:[.,]\d+)?\s*(?:ml|cl|l|lt|ltr|g|gm|gms|kg|fl\.?\s*oz\.?|oz)\b\s*",
        "",
        raw,
        flags=re.IGNORECASE,
    ).strip(" \t\r\n:;-–—|,+.")
    if stripped_lead and len(re.findall(r"[A-Za-z]{2,}", stripped_lead)) >= 1:
        raw = stripped_lead
    stripped_q = _TRAILING_PACK_QTY_RE.sub("", raw).strip(" \t\r\n:;-–—|,+.")
    if stripped_q and len(re.findall(r"[A-Za-z]{2,}", stripped_q)) >= 1 and not re.search(r"\b(?:tablets?|capsules?|ip|bp|usp)\b", raw, re.IGNORECASE):
        raw = stripped_q
    words = _dedup_clipped_tokens(raw.split())
    while len(words) >= 3 and words[-1].upper() in {"MI", "VALUE", "UOO", "EA", "XXX"}:
        words = words[:-1]
    raw = " ".join(words).strip()
    norm = raw
    # Capitalize leading lowercase brand word when paired with TitleCase product words (e.g. "xiaomi Type-C Earphones 1")
    if len(words) >= 2 and words[0].isalpha() and words[0].islower() and len(words[0]) >= 3:
        if any(w[:1].isupper() for w in words[1:]):
            norm = f"{words[0][0].upper()}{words[0][1:]} {' '.join(words[1:])}"
    return raw, norm


def _can_stack_brand_and_title(top: TextLine, bottom: TextLine, med_h: float, max_dy_mult: float = 1.65) -> bool:
    """Return True if *top* and *bottom* form adjacent centered/aligned hero title tiers."""
    if (
        top.is_vertical or bottom.is_vertical
        or top.is_nutrition or bottom.is_nutrition
        or top.is_ingredients or bottom.is_ingredients
        or top.is_non_title_section or bottom.is_non_title_section
    ):
        return False
    if not (top.bbox and bottom.bbox):
        return False

    top_h = _line_text_height(top)
    bot_h = _line_text_height(bottom)
    dy = bottom.y1 - top.y2
    ref_h = max(med_h, top_h, bot_h, 12.0)
    top_cx = 0.5 * (top.x1 + top.x2)
    bot_cx = 0.5 * (bottom.x1 + bottom.x2)
    cx_diff = abs(top_cx - bot_cx)
    min_dy = -0.62 * ref_h if cx_diff <= 1.2 * ref_h else -0.35 * ref_h
    max_gap = max(max_dy_mult * bot_h, max_dy_mult * med_h, 0.55 * top_h)
    if dy < min_dy or dy > max_gap:
        return False

    # Similar column alignment (left-aligned, centered, or horizontal column overlap)
    left_diff = abs(top.x1 - bottom.x1)
    col_span = max(abs(top.x2 - top.x1), abs(bottom.x2 - bottom.x1), 1.0)
    h_ov = min(top.x2, bottom.x2) - max(top.x1, bottom.x1)
    if left_diff > max(3.0 * ref_h, 75.0) and cx_diff > max(3.5 * ref_h, 0.65 * col_span, 95.0) and h_ov <= 0.0:
        return False

    top_t = _line_clean_title_text(top)
    bot_t = _line_clean_title_text(bottom)
    if not top_t or not bot_t:
        return False
    is_plus_qual = bool(re.fullmatch(r"[A-Za-z]\d{1,3}\+", bot_t))
    top_words = top_t.split()
    bot_words = bot_t.split()
    top_honorific = bool(re.search(r"\b(?:dr|mr|ms|st|jr|sr)\.$", top_t, re.IGNORECASE))
    top_brand_excl = (
        len(top_words) == 1
        and re.fullmatch(r"[A-Za-z0-9]{2,10}!", top_t) is not None
        and top_t.lower() not in _PROMO_SINGLE_EXCL_WORDS
    )
    if (
        (top_t[-1] in ",?:;" or (top_t[-1] == "." and not top_honorific) or (top_t[-1] == "!" and not top_brand_excl))
        or ":" in bot_t
        or _TITLE_QUALIFIER_RE.match(top_t)
        or (_TITLE_QUALIFIER_RE.match(bot_t) and not is_plus_qual)
    ):
        return False
    if len(top_words) == 1 and top_t.lower() in {"cell", "step", "tip", "code", "more"} and top_h < 0.85 * bot_h:
        return False
    if top_h < 0.22 * bot_h or (top_h < 0.40 * bot_h and len(top_t) <= 4 and not top_brand_excl and not re.fullmatch(r"[A-Za-z]\d", top_t)):
        return False

    if not (1 <= len(top_words) <= 4 and 1 <= len(bot_words) <= 5 and len(top_words) + len(bot_words) <= 7):
        return False
    # Block prose-like lowercase multi-word lines unless they carry a product category noun
    if bot_t[0].islower() and len(bot_words) >= 4 and not _PRODUCT_CATEGORY_NOUN_RE.search(bot_t):
        return False
    if any(any(c.isdigit() for c in w) or ":" in w or "," in w for w in top_words if not re.match(r"^\d+x\b|^[A-Za-z]\d$", w, re.I)):
        return False
    # Reject short all-caps alphanumeric codes like "REL 11" stacking onto brand names (preserve "Q10+" vitamin suffix)
    if any(w.isdigit() for w in bot_words) and not is_plus_qual and not _PRODUCT_CATEGORY_NOUN_RE.search(bot_t) and not any(len(re.findall(r"[A-Za-z]", w)) >= 4 for w in bot_words):
        return False

    if _is_promotional_tagline(top_t) or _is_promotional_tagline(bot_t):
        return False
    # Reject redundant modifier tails duplicating brand/title tokens ("Pril Kraft Gel" + "with Pril")
    if bot_words[0].lower() in {"with", "for", "from", "by"} and len(bot_words) <= 3:
        top_toks = {w.lower() for w in top_words}
        if any(w.lower() in top_toks for w in bot_words[1:]):
            return False

    # Prevent tiny legal/micro-print stacking below hero banner unless it carries a category noun
    min_bot_ratio = 0.70 if _PRODUCT_CATEGORY_NOUN_RE.search(bot_t) else 0.85
    if bot_h < min_bot_ratio * med_h and bot_h < 0.20 * top_h:
        return False
    if len(bot_words) == 1:
        if len(re.findall(r"[A-Za-z]", bot_t)) < 3 and not is_plus_qual:
            return False
        is_cat_single = bool(_PRODUCT_CATEGORY_NOUN_RE.search(bot_t))
        min_single_med = 0.85 if len(bot_t) >= 6 else 1.05
        if not is_cat_single and not is_plus_qual and bot_h < 0.45 * top_h and bot_h < min_single_med * med_h:
            return False

    bad_top = False if _is_short_hero_logo_token(top_t) else is_identifier_or_noise(top_t)[0]
    bad_bot, _ = is_identifier_or_noise(bot_t)
    if bad_top or bad_bot:
        return False

    return True


def _can_attach_title_qualifier(base: TextLine, qual: TextLine) -> bool:
    """Return True if *qual* is a prominent strength/concentration token directly below *base*."""
    if (
        base.is_vertical or qual.is_vertical
        or base.is_nutrition or qual.is_nutrition
        or base.is_ingredients or qual.is_ingredients
    ):
        return False
    if not (base.bbox and qual.bbox):
        return False

    q_txt = qual.text.strip()
    if not _TITLE_QUALIFIER_RE.match(q_txt):
        return False

    dy = qual.y1 - base.y2
    if dy < -0.2 * base.height or dy > max(1.6 * base.height, 26.0):
        return False

    # Must be visually prominent (comparable font height to the title itself)
    if qual.height < 0.72 * base.height:
        return False

    # Horizontally overlapping or aligned to left/right edge of the title
    h_overlap = min(base.x2, qual.x2) - max(base.x1, qual.x1)
    edge_aligned = abs(base.x2 - qual.x2) <= 28.0 or abs(base.x1 - qual.x1) <= 28.0
    return h_overlap > 0.0 or edge_aligned


def extract_product_name_candidates(
    img_doc: ImageDocument,
    explicit_label_seen_ref: Optional[List[bool]] = None,
) -> List[Candidate]:
    """Generate ranked PRODUCT_NAME candidates for a single isolated ImageDocument."""
    candidates: List[Candidate] = []
    med_h = max(img_doc.median_line_height, 10.0)
    # Penalize back/declaration/ingredients dense panels relative to clean front panels
    decl_line_count = sum(1 for ln in img_doc.lines if ln.is_nutrition or ln.is_ingredients or ln.is_non_title_section)
    has_dense_decl = any(ln.is_ingredients or ln.is_nutrition for ln in img_doc.lines) or decl_line_count >= 2
    img_panel_bias = -1.25 if has_dense_decl else 0.35

    # 0. Structured Brand + Model + Generic Name assembly & Registered Trademark Brand extraction
    brand_val: Optional[str] = None
    brand_line: Optional[TextLine] = None
    tm_brand_val: Optional[str] = None
    tm_brand_line: Optional[TextLine] = None
    model_val: Optional[str] = None
    generic_val: Optional[str] = None
    generic_line: Optional[TextLine] = None
    _TM_STOP_WORDS = frozenset({"it", "this", "the", "a", "an", "logo", "mark", "name", "word", "symbol", "device", "label", "herein"})
    for ln in img_doc.lines:
        if ln.is_nutrition or ln.is_ingredients:
            continue
        m_tm = re.search(
            r"\b([A-Z][A-Za-z0-9'&\.\-]{1,25}(?:\s+[A-Z][A-Za-z0-9'&\.\-]{1,20})?)\s+is\s+(?:a\s+|the\s+)?registered\s+trademarks?\b",
            ln.text.strip(),
        )
        if m_tm and not tm_brand_val:
            cand_tm = m_tm.group(1).strip(" .,:;-")
            if cand_tm.lower() not in _TM_STOP_WORDS and len(re.findall(r"[A-Za-z]", cand_tm)) >= 3:
                tm_brand_val, tm_brand_line = cand_tm, ln
        m_b = re.match(r"^\s*brand(?:\s+name)?\s*[:\-]\s*(.+)$", ln.text.strip(), re.IGNORECASE)
        if m_b and not brand_val:
            cand_b = m_b.group(1).strip(" .,:;-")
            if 2 <= len(cand_b) <= 35:
                brand_val, brand_line = cand_b, ln
        elif not brand_val and re.fullmatch(r"\s*brand(?:\s+name)?\s*[:\-]?\s*", ln.text.strip(), re.IGNORECASE) and ln.bbox:
            l_cy = 0.5 * (ln.y1 + ln.y2)
            l_h = max(ln.height, 14.0)
            for adj in img_doc.lines:
                if adj is ln or not adj.bbox or adj.x1 < ln.x1 - 10.0:
                    continue
                a_cy = 0.5 * (adj.y1 + adj.y2)
                if abs(a_cy - l_cy) <= 1.2 * l_h:
                    m_adj = re.match(r"^\s*[:\-]\s*(.+)$", adj.text.strip())
                    if m_adj:
                        cand_b = m_adj.group(1).strip(" .,:;-")
                        if 2 <= len(cand_b) <= 35 and not _PRODUCT_CATEGORY_NOUN_RE.search(cand_b):
                            brand_val, brand_line = cand_b, adj
                            break
        m_m = re.match(r"^\s*model(?:\s*(?:id|no\.?|name))?\s*[:\-]\s*(.+)$", ln.text.strip(), re.IGNORECASE)
        if m_m and not model_val:
            cand_m = m_m.group(1).split(",")[0].strip(" .,:;-")
            if 2 <= len(cand_m) <= 35:
                model_val = cand_m
        m_g = re.match(
            r"^\s*(?:generic\s+name(?:\s+of\s+(?:the\s+)?commodity)?|commodity(?:\s+name)?|product(?:\s+type)?)\s*[:\-]\s*(.+)$",
            ln.text.strip(),
            re.IGNORECASE,
        )
        if m_g and not generic_val:
            cand_g = m_g.group(1).strip(" .,:;-")
            if 2 <= len(cand_g) <= 45:
                generic_val, generic_line = cand_g, ln
    if tm_brand_val and tm_brand_line is not None:
        tb_raw, tb_norm = _clean_product_title(tm_brand_val)
        if tb_norm and not is_identifier_or_noise(tb_norm)[0]:
            candidates.append(
                Candidate(
                    field_name="PRODUCT_NAME",
                    raw_value=tb_raw,
                    normalized_value=tb_norm,
                    confidence=tm_brand_line.confidence,
                    source_image_id=img_doc.source_image_id,
                    bounding_box=tm_brand_line.bbox,
                    source_text=tm_brand_line.text,
                    source_block_indices=tm_brand_line.block_indices,
                    label_tier="none",
                    semantic_role="visual_title",
                    completeness_score=0.95,
                    source_kind="line",
                    is_vertical=False,
                    extra_score=0.85,
                    reason="trademark_registered_brand",
                )
            )
    eff_brand_val = brand_val or tm_brand_val
    eff_brand_line = brand_line or tm_brand_line
    if eff_brand_val and generic_val:
        parts = [eff_brand_val]
        if model_val and model_val.lower() not in eff_brand_val.lower():
            parts.append(model_val)
        parts.append(generic_val)
        s_raw, s_norm = _clean_product_title(" ".join(parts))
        ref_lns = [x for x in (eff_brand_line, generic_line) if x is not None and x.bbox]
        candidates.append(
            Candidate(
                field_name="PRODUCT_NAME",
                raw_value=s_raw,
                normalized_value=s_norm,
                confidence=min((x.confidence for x in ref_lns), default=0.90),
                source_image_id=img_doc.source_image_id,
                bounding_box=union_bboxes([x.bbox for x in ref_lns]) if ref_lns else None,
                source_text=" | ".join(x.text for x in ref_lns),
                source_block_indices=[bi for x in ref_lns for bi in x.block_indices],
                label_tier="strong",
                semantic_role="primary",
                completeness_score=1.85,
                source_kind="line",
                is_vertical=False,
                extra_score=0.5,
                reason="structured_brand_model_generic",
            )
        )
        if explicit_label_seen_ref is not None:
            explicit_label_seen_ref[0] = True

    # 1. Explicit PRODUCT_NAME labeled lines (e.g., "Product Name: Earphones") & statutory inline sentences
    for line in img_doc.lines:
        if line.is_nutrition or line.is_ingredients:
            continue
        m_inline = _STATUTORY_INLINE_EXTRACT_RE.search(line.text)
        if m_inline:
            inl = m_inline.group(1).strip(" \t.:;-")
            if 2 <= len(inl.split()) <= 5 and _PRODUCT_CATEGORY_NOUN_RE.search(inl):
                bad_in, _ = is_identifier_or_noise(inl)
                if not bad_in:
                    in_raw, in_norm = _clean_product_title(inl)
                    candidates.append(
                        Candidate(
                            field_name="PRODUCT_NAME",
                            raw_value=in_raw,
                            normalized_value=in_norm,
                            confidence=line.confidence,
                            source_image_id=img_doc.source_image_id,
                            bounding_box=line.bbox,
                            source_text=line.text,
                            source_block_indices=line.block_indices,
                            label_tier="medium",
                            semantic_role="primary",
                            completeness_score=1.55,
                            source_kind="line",
                            is_vertical=line.is_vertical,
                            extra_score=0.35,
                            reason="statutory_inline_declaration",
                        )
                    )
        matches = get_field_label_matches(line.text, "PRODUCT_NAME")
        if not matches:
            continue
        if explicit_label_seen_ref is not None:
            explicit_label_seen_ref[0] = True

        after_match = line.text[matches[0].end:]
        m_pn_model = re.match(
            r"^\s*[/&,\s]+model(?:\s*(?:name|no\.?|id))?\s*[:\-–]+\s*(.+)$",
            after_match,
            re.IGNORECASE,
        )
        if m_pn_model:
            anchor = matches[0]
            val_raw = re.split(r"\b(?:mrp|net\s+qty|net\s+quantity|mfg|pkd|exp|best\s+before)\b", m_pn_model.group(1), maxsplit=1, flags=re.IGNORECASE)[0].strip(" \t:;-")
        else:
            stripped = strip_after_label(line.text, "PRODUCT_NAME")
            if not stripped:
                continue
            val_raw, anchor = stripped
            val_raw = re.sub(
                r"^\s*(?:[/&,\s]+(?:model(?:\s*(?:name|no\.?|id))?))\s*[:\-–]*\s*",
                "",
                val_raw or "",
                flags=re.IGNORECASE,
            ).strip()
        if not val_raw:
            candidates.append(
                Candidate(
                    field_name="PRODUCT_NAME",
                    raw_value=None,
                    normalized_value=None,
                    confidence=line.confidence,
                    source_image_id=img_doc.source_image_id,
                    bounding_box=line.bbox,
                    source_text=line.text,
                    source_block_indices=line.block_indices,
                    label_tier=anchor.tier,
                    semantic_role="primary",
                    status_hint="UNCERTAIN",
                    reason=f"empty_product_name_label({anchor.alias})",
                )
            )
            continue

        bad, _ = is_identifier_or_noise(val_raw)
        if bad:
            continue

        clean_raw, clean_norm = _clean_product_title(val_raw)
        if brand_val and brand_val.lower() not in clean_norm.lower():
            clean_raw = f"{brand_val} {clean_raw}"
            clean_norm = f"{brand_val} {clean_norm}"
        # Value-only bbox if label sits strictly inside first block of multi-block line
        bbox = line.bbox
        block_indices = line.block_indices
        conf = line.confidence
        if len(line.blocks) >= 2 and matches[0].start <= len(line.blocks[0].text):
            val_blocks = [b for b in line.blocks[1:] if b.text.strip()]
            if val_blocks:
                bbox = union_bboxes([b.bbox for b in val_blocks]) or bbox
                block_indices = [b.block_idx for b in val_blocks]
                conf = sum(b.confidence for b in val_blocks) / len(val_blocks)

        n_words = len(clean_norm.split())
        comp = 1.15 + 0.25 * min(3, max(0, n_words - 1))  # 1 word -> 1.15, 2 words -> 1.40, 4+ words -> 1.90
        is_generic_commodity = anchor.alias in {"commodity", "generic name of commodity"} and not brand_val
        tier_eff = "medium" if is_generic_commodity else anchor.tier
        extra_eff = -0.35 if is_generic_commodity else 0.0
        candidates.append(
            Candidate(
                field_name="PRODUCT_NAME",
                raw_value=clean_raw,
                normalized_value=clean_norm,
                confidence=conf,
                source_image_id=img_doc.source_image_id,
                bounding_box=bbox,
                source_text=line.text,
                source_block_indices=block_indices,
                label_tier=tier_eff,
                semantic_role="primary",
                completeness_score=comp,
                source_kind="line",
                is_vertical=line.is_vertical,
                extra_score=extra_eff,
                reason=f"explicit_label={anchor.alias}",
            )
        )

    # 2. Visual prominence / clean banner titles across horizontal lines (and prominent wide vertical brand logos)
    boxed_horiz = [
        ln for ln in img_doc.lines
        if ln.bbox and not ln.is_vertical and not ln.is_ingredients and not ln.is_nutrition and not ln.is_non_title_section
    ]
    min_y = min((ln.y1 for ln in boxed_horiz), default=0.0)
    max_y = max((ln.y2 for ln in boxed_horiz), default=1.0)
    y_span = max(1.0, max_y - min_y)
    max_horiz_h = max((_line_text_height(ln) for ln in boxed_horiz), default=med_h)

    horiz_rank = 0
    for i, line in enumerate(img_doc.lines):
        if line.is_nutrition or line.is_ingredients or line.is_non_title_section:
            continue
        if line.is_vertical:
            # Allow wide hero vertical brand logos and chain up to 4 adjacent parallel vertical title lines
            vt = _line_clean_title_text(line)
            if (
                line.bbox
                and line.confidence >= 0.70
                and 1 <= len(vt.split()) <= 3
                and len(re.findall(r"[A-Za-z]", vt)) >= 4
                and not re.search(r"\b(?:lot|batch|pkd|mfd|mfg|exp|mrp|ingredients?|address|regn)\b", vt, re.IGNORECASE)
                and (line.x2 - line.x1) >= max(1.2 * med_h, 42.0)
                and (line.y2 - line.y1) >= max(2.8 * med_h, 140.0)
            ):
                bad_v, _ = is_identifier_or_noise(vt)
                if not bad_v and not _is_promotional_tagline(vt):
                    c_raw, c_norm = _clean_product_title(vt)
                    vw = max(1.0, line.x2 - line.x1)
                    candidates.append(
                        Candidate(
                            field_name="PRODUCT_NAME",
                            raw_value=c_raw,
                            normalized_value=c_norm,
                            confidence=line.confidence,
                            source_image_id=img_doc.source_image_id,
                            bounding_box=line.bbox,
                            source_text=line.text,
                            source_block_indices=line.block_indices,
                            label_tier="none",
                            semantic_role="visual_title",
                            completeness_score=1.05,
                            source_kind="line",
                            is_vertical=True,
                            extra_score=1.20 + img_panel_bias,
                            reason="vertical_hero_brand_logo",
                        )
                    )
                    # Collect adjacent parallel vertical lines sharing the vertical hero band
                    chain = [line]
                    used_ids = {id(line)}
                    while len(chain) < 4:
                        cur = chain[-1]
                        cw = max(1.0, cur.x2 - cur.x1)
                        ch = max(1.0, cur.y2 - cur.y1)
                        best_next = None
                        best_gap = 1e9
                        for other_v in img_doc.lines:
                            if id(other_v) in used_ids or not other_v.is_vertical or not other_v.bbox:
                                continue
                            ov_t = _line_clean_title_text(other_v)
                            ov_w = max(1.0, other_v.x2 - other_v.x1)
                            if (
                                other_v.confidence < (0.88 if len(ov_t) <= 5 else 0.72)
                                or (len(ov_t) <= 5 and ov_w < 0.48 * cw)
                                or ":" in ov_t
                                or not (1 <= len(ov_t.split()) <= 4)
                                or _is_promotional_tagline(ov_t)
                                or re.search(r"\b(?:lot|batch|pkd|mfd|mfg|exp|mrp|ingredients?|address|regn)\b", ov_t, re.IGNORECASE)
                            ):
                                continue
                            bad_ov, _ = is_identifier_or_noise(ov_t)
                            if bad_ov:
                                continue
                            y_ov = min(cur.y2, other_v.y2) - max(cur.y1, other_v.y1)
                            x_gap = max(0.0, max(cur.x1, other_v.x1) - min(cur.x2, other_v.x2))
                            if y_ov >= 0.30 * min(ch, max(1.0, other_v.y2 - other_v.y1)) and x_gap <= max(1.5 * max(vw, cw), 120.0):
                                if x_gap < best_gap:
                                    best_gap = x_gap
                                    best_next = other_v
                        if best_next is None:
                            break
                        chain.append(best_next)
                        used_ids.add(id(best_next))
                        # Sort stacked vertical lines from right-most / top-most brand reading order when brand word leads or by x desc then y
                        ordered = sorted(
                            chain,
                            key=lambda ln: (0 if _PRODUCT_CATEGORY_NOUN_RE.search(ln.text) else -1, ln.x1),
                        ) if any(ln.text.strip().isupper() and len(ln.text.split()) == 1 for ln in chain) else chain
                        joined_v = " ".join(_line_clean_title_text(x) for x in ordered)
                        if len(joined_v.split()) <= 7:
                            p_raw, p_norm = _clean_product_title(joined_v)
                            has_cn = bool(_PRODUCT_CATEGORY_NOUN_RE.search(p_norm))
                            candidates.append(
                                Candidate(
                                    field_name="PRODUCT_NAME",
                                    raw_value=p_raw,
                                    normalized_value=p_norm,
                                    confidence=min(x.confidence for x in chain),
                                    source_image_id=img_doc.source_image_id,
                                    bounding_box=union_bboxes([x.bbox for x in chain if x.bbox]),
                                    source_text=" | ".join(x.text for x in ordered),
                                    source_block_indices=[bi for x in ordered for bi in x.block_indices],
                                    label_tier="none",
                                    semantic_role="visual_title",
                                    completeness_score=min(1.85, (1.70 if has_cn else 1.45) + 0.08 * (len(chain) - 2)),
                                    source_kind="line",
                                    is_vertical=True,
                                    extra_score=(2.05 if has_cn else 1.55) + 0.25 * (len(chain) - 2) + img_panel_bias,
                                    reason="vertical_hero_brand_and_subtitle",
                                )
                            )
            continue
        txt = _line_clean_title_text(line)
        if ":" in txt or len(txt) > 90:
            continue
        if line.confidence < 0.65 and len(boxed_horiz) > 4:
            continue

        is_short_logo = _is_short_hero_logo_token(txt)
        bad, _ = is_identifier_or_noise(txt)
        if (bad and not is_short_logo) or _is_promotional_tagline(txt):
            continue

        current_rank = horiz_rank
        horiz_rank += 1

        clean_raw, clean_norm = _clean_product_title(txt)
        # Never emit a standalone percentage or SPF token (e.g. "SPF 90", "02%", "100%") as product name
        if _TITLE_QUALIFIER_RE.match(clean_norm):
            continue
        words = clean_norm.split()
        has_box = bool(line.bbox and img_doc.estimated_height > 0)
        eff_h = _line_text_height(line)
        has_cat_noun = bool(_PRODUCT_CATEGORY_NOUN_RE.search(clean_norm))
        qualifier_attached = False

        # Single prominent descriptive word/short hero logo or multi-word banner candidate (up to 6 words)
        if (len(words) >= 2 or len(words[0]) >= 4 or is_short_logo) and len(words) <= 6:
            if has_box:
                height_ratio = eff_h / med_h
                prom_ratio = eff_h / max(max_horiz_h, 1.0)
                y_pos_ratio = (line.y1 - min_y) / y_span
                is_large_header = height_ratio >= 1.25 and len(words) >= 2
                is_upper_clean = (
                    (y_pos_ratio <= 0.45 or current_rank <= 2)
                    and len(words) >= 2
                    and (height_ratio >= 0.90 or (has_cat_noun and height_ratio >= 0.72 and y_pos_ratio <= 0.35))
                )
                is_sparse_front = len(boxed_horiz) <= 8 and len(words) >= 2 and y_pos_ratio <= 0.85
                is_prominent_short = (
                    is_short_logo
                    and len(words) == 1
                    and y_pos_ratio <= 0.60
                    and (
                        (prom_ratio >= 0.72 and height_ratio >= 1.35)
                        or (len(boxed_horiz) <= 8 and height_ratio >= 1.05 and prom_ratio >= 0.65)
                    )
                )
                is_top_brand_single = (
                    len(words) == 1
                    and len(re.findall(r"[A-Za-z]", words[0])) >= 5
                    and words[0].lower() not in _SHORT_LOGO_STOPLIST
                    and y_pos_ratio <= 0.22
                    and height_ratio >= 1.10
                    and line.confidence >= 0.90
                )
                is_prominent_single_word = (
                    len(words) == 1
                    and (len(re.findall(r"[A-Za-z]", words[0])) >= 4 or is_short_logo)
                    and (prom_ratio >= 0.85 or (prom_ratio >= 0.70 and height_ratio >= 2.0) or is_prominent_short or is_top_brand_single)
                    and y_pos_ratio <= 0.55
                    and (height_ratio >= 1.50 or is_prominent_short or is_top_brand_single or (len(boxed_horiz) <= 8 and height_ratio >= 1.05))
                )
                if is_large_header or is_upper_clean or is_sparse_front or is_prominent_single_word:
                    # Visual prominence drives visual-title ranking rather than raw text length
                    extra = 0.0
                    if height_ratio >= 1.15:
                        extra += min(2.2, 1.4 * (height_ratio - 1.0))
                    if prom_ratio >= 0.85:
                        extra += 0.9
                    elif prom_ratio < 0.70:
                        extra -= 0.4
                    if y_pos_ratio <= 0.35:
                        extra += 0.3
                    if has_cat_noun and len(words) >= 2 and prom_ratio >= 0.70:
                        extra += 0.85 if y_pos_ratio <= 0.45 else 0.45
                    if len(words) >= 6 and not has_cat_noun:
                        extra -= 0.6
                    comp = 1.25 if len(words) >= 2 else 1.0
                    if has_cat_noun and len(words) >= 3 and prom_ratio >= 0.70:
                        comp = 1.45
                    candidates.append(
                        Candidate(
                            field_name="PRODUCT_NAME",
                            raw_value=clean_raw,
                            normalized_value=clean_norm,
                            confidence=line.confidence,
                            source_image_id=img_doc.source_image_id,
                            bounding_box=line.bbox,
                            source_text=line.text,
                            source_block_indices=line.block_indices,
                            label_tier="none",
                            semantic_role="visual_title",
                            completeness_score=comp,
                            source_kind="line",
                            is_vertical=False,
                            extra_score=extra + img_panel_bias,
                            reason=f"visual_title(h_ratio={height_ratio:.2f},prom={prom_ratio:.2f})",
                        )
                    )

                    # Combine prominent title with directly following strength/concentration qualifier (e.g. "Salicylic Acid" + "02%")
                    qualifier_attached = False
                    if height_ratio >= 1.20 or (len(boxed_horiz) <= 8 and prom_ratio >= 0.85):
                        for offset in (1, 2):
                            if i + offset >= len(img_doc.lines):
                                break
                            qual = img_doc.lines[i + offset]
                            if _can_attach_title_qualifier(line, qual):
                                q_raw, q_norm = _clean_product_title(f"{clean_raw} {qual.text.strip()}")
                                qualifier_attached = True
                                candidates.append(
                                    Candidate(
                                        field_name="PRODUCT_NAME",
                                        raw_value=q_raw,
                                        normalized_value=q_norm,
                                        confidence=min(line.confidence, qual.confidence),
                                        source_image_id=img_doc.source_image_id,
                                        bounding_box=union_bboxes([line.bbox, qual.bbox]),
                                        source_text=f"{line.text} | {qual.text}",
                                        source_block_indices=line.block_indices + qual.block_indices,
                                        label_tier="none",
                                        semantic_role="visual_title",
                                        completeness_score=1.45,
                                        source_kind="line",
                                        is_vertical=False,
                                        extra_score=extra + 0.45,
                                        reason=f"prominent_title_with_qualifier(h_ratio={height_ratio:.2f})",
                                    )
                                )
                                break
            elif len(words) >= 2:
                qualifier_attached = False
                candidates.append(
                    Candidate(
                        field_name="PRODUCT_NAME",
                        raw_value=clean_raw,
                        normalized_value=clean_norm,
                        confidence=line.confidence,
                        source_image_id=img_doc.source_image_id,
                        bounding_box=line.bbox,
                        source_text=line.text,
                        source_block_indices=line.block_indices,
                        label_tier="none",
                        semantic_role="fallback",
                        completeness_score=0.8,
                        source_kind="fallback",
                        is_vertical=False,
                        extra_score=-0.3,
                        reason="unboxed_clean_fallback",
                    )
                )
        else:
            qualifier_attached = False

        # Check stacked Brand + Variant + Product Title column (up to 7 aligned hero lines, skipping at most 2 intermediate sub-badge/divider lines)
        if not qualifier_attached:
            stack = [line]
            cur_idx = i
            skipped_inter = 0
            while len(stack) < 7 and cur_idx + 1 < len(img_doc.lines):
                matched_nxt = None
                for step in (1, 2, 3):
                    if cur_idx + step >= len(img_doc.lines):
                        break
                    if step >= 2:
                        if skipped_inter + (step - 1) > 2:
                            break
                        inters = img_doc.lines[cur_idx + 1:cur_idx + step]
                        if any(it.is_nutrition or it.is_ingredients or it.is_vertical or any(ch in it.text for ch in ":@") for it in inters):
                            break
                    cand_nxt = img_doc.lines[cur_idx + step]
                    dy_mult = 2.4 if step >= 2 else 1.65
                    if _can_stack_brand_and_title(stack[-1], cand_nxt, med_h, max_dy_mult=dy_mult):
                        joined_words = sum(len(_line_clean_title_text(x).split()) for x in stack) + len(_line_clean_title_text(cand_nxt).split())
                        if joined_words <= 8:
                            matched_nxt = (cur_idx + step, cand_nxt, step - 1)
                            break
                if matched_nxt is None:
                    break
                next_idx, nxt_ln, used_skip = matched_nxt
                skipped_inter += used_skip
                stack.append(nxt_ln)
                cur_idx = next_idx

                s_raw, s_norm = _clean_product_title(" ".join(_line_clean_title_text(x) for x in stack))
                if is_identifier_or_noise(s_norm)[0]:
                    stack.pop()
                    break
                if _is_promotional_tagline(s_norm):
                    continue
                # Recompute peak visual height across all lines in the stack so full multi-line titles outscore subsets
                avg_h = max(_line_text_height(x) for x in stack)
                h_ratio = avg_h / med_h
                prom_ratio = avg_h / max(max_horiz_h, 1.0)
                y_pos = (stack[0].y1 - min_y) / y_span
                if y_pos <= 0.72 or len(boxed_horiz) <= 10:
                    s_extra = min(2.3, 1.35 * max(0.0, h_ratio - 0.95))
                    if prom_ratio >= 0.85:
                        s_extra += 0.9
                    elif prom_ratio < 0.70:
                        s_extra -= 0.3
                    if y_pos <= 0.40:
                        s_extra += 0.35
                    has_cat = bool(_PRODUCT_CATEGORY_NOUN_RE.search(s_norm))
                    if has_cat:
                        s_extra += 1.05
                    s_extra += 0.16 * (len(stack) - 2) + img_panel_bias
                    comp_s = min(1.92, (1.62 if has_cat else 1.45) + 0.09 * (len(stack) - 2))
                    rsn = "stacked_brand_title_header" if len(stack) == 2 else "stacked_3line_title_header"
                    candidates.append(
                        Candidate(
                            field_name="PRODUCT_NAME",
                            raw_value=s_raw,
                            normalized_value=s_norm,
                            confidence=min(x.confidence for x in stack),
                            source_image_id=img_doc.source_image_id,
                            bounding_box=union_bboxes([x.bbox for x in stack if x.bbox]),
                            source_text=" | ".join(x.text for x in stack),
                            source_block_indices=[bi for x in stack for bi in x.block_indices],
                            label_tier="none",
                            semantic_role="visual_title",
                            completeness_score=comp_s,
                            source_kind="line",
                            is_vertical=False,
                            extra_score=s_extra,
                            reason=rsn,
                        )
                    )

    return candidates


def pick_product_name_from_blocks(
    ocr_blocks: Sequence[Dict[str, Any]],
    default_image_id: str = "img1",
) -> Tuple[Optional[str], float, Optional[str]]:
    """Standalone helper for ProductClassifier fallback without naive keyword skipping."""
    from services.extraction.arbitration import arbitrate_candidates
    from services.extraction.document import build_structured_document

    if not ocr_blocks:
        return None, 0.0, None

    doc = build_structured_document(ocr_blocks, default_image_id=default_image_id)
    explicit_seen = [False]
    all_cands: List[Candidate] = []
    for img_doc in doc.images.values():
        all_cands.extend(extract_product_name_candidates(img_doc, explicit_label_seen_ref=explicit_seen))

    decl = arbitrate_candidates("PRODUCT_NAME", all_cands, explicit_label_seen=explicit_seen[0])
    if decl.extraction_status == "FOUND" and decl.normalized_value:
        return str(decl.normalized_value), decl.confidence, decl.selection_reason
    return None, 0.0, None


def _is_title_line(line: TextLine, usual: float) -> bool:
    text = line.text.strip()
    # Nutrition context can spill onto a headline; nothing that large is a table row.
    nutrition = line.is_nutrition and _line_text_height(line) < 2.5 * usual
    return bool(
        text and not nutrition and not getattr(line, "is_ingredients", False)
        and len(text.split()) <= 6 and not text.endswith((".", ",", ":", ";"))
        and not is_identifier_or_noise(text)[0] and not _is_promotional_tagline(text)
        and not _PROMO_OPENER_RE.search(text) and not match_field_labels(text)
    )


def _stacked(upper: TextLine, lower: TextLine) -> bool:
    height = max(upper.y2 - upper.y1, lower.y2 - lower.y1)
    return (-0.4 * height <= lower.y1 - upper.y2 <= 0.6 * height and min(upper.x2, lower.x2) > max(upper.x1, lower.x1)
            and 0.6 <= (upper.y2 - upper.y1) / max(lower.y2 - lower.y1, 1) <= 1.7)


def find_generic_name_title(images) -> Optional[Tuple[str, List[TextLine], str]]:
    """Largest title-sized line naming a kind of product, with a title line stacked on it.

    Returns (text, lines, source_image_id) or None.
    """
    best = None
    for img_doc in images:
        usual = img_doc.median_line_height
        for line in img_doc.lines:
            size = _line_text_height(line)
            if (usual > 0 and size >= 1.4 * usual and _PRODUCT_CATEGORY_NOUN_RE.search(line.text)
                    and _is_title_line(line, usual) and (best is None or size > best[0])):
                best = (size, line, img_doc)
    if best is None:
        return None
    _, line, img_doc = best
    lines = [line]
    above = [other for other in img_doc.lines
             if other is not line and not other.is_vertical and not line.is_vertical
             and _is_title_line(other, img_doc.median_line_height) and _stacked(other, line)]
    if above:
        lines.insert(0, max(above, key=lambda other: other.y2))
    return " ".join(part.text.strip() for part in lines), lines, img_doc.source_image_id


def find_generic_name_below(img_doc: ImageDocument, box: Sequence[float]) -> Optional[TextLine]:
    """A line naming the kind of product printed directly under an already chosen title."""
    x1, _, x2, y2 = box
    for line in sorted(img_doc.lines, key=lambda candidate: candidate.y1):
        height = line.y2 - line.y1
        if (not line.is_vertical and len(line.text.split()) <= 3 and -0.4 * height <= line.y1 - y2 <= 1.2 * height
                and min(x2, line.x2) > max(x1, line.x1) and _PRODUCT_CATEGORY_NOUN_RE.search(line.text)
                and _is_title_line(line, img_doc.median_line_height)):
            return line
    return None


def has_product_noun(text: str) -> bool:
    return bool(_PRODUCT_CATEGORY_NOUN_RE.search(text or ""))
