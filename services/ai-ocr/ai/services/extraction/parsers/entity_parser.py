import re
from typing import Optional, Tuple, Any, Dict, List

from services.extraction.lexicon import (
    detect_leading_label,
    is_non_declaration_label,
    match_field_labels,
)

ENTITY_ALIASES: Dict[str, List[str]] = {
    "MANUFACTURER": [
        "manufactured, packed & marketed by",
        "manufactured, packed and marketed by",
        "manufactured packed and marketed by",
        "manufactured & marketed by",
        "manufactured and marketed by",
        "manufactured & packed by",
        "manufactured and packed by",
        "mfg. & pkd. by",
        "mfg & pkd by",
        "mfg.&pkd.by",
        "mfd. & mktd. by",
        "mfd & mktd by",
        "mfd. & mkt. by",
        "mfd & mkt by",
        "manufactured by",
        "mamuactured by",
        "manufacturer",
        "manufactured in india by",
        "mfd by",
        "mfd. by",
        "manulactured by",
        "mfg by",
        "mfg. by",
        "man by",
        "man. by",
        "manury",
        "mfgd by",
        "mfgd. by",
        "mfd under",
        "mfd. under",
        "produced by",
        "producer",
        "made by",
        "bottled by",
    ],
    "IMPORTER": [
        "diimport dan diedarkan oleh",
        "dimport dan diedarkan oleh",
        "diimport oleh",
        "dimport oleh",
        "diedarkan oleh",
        "imported & marketed by",
        "imported and marketed by",
        "imported/marketed by",
        "imported & distributed by",
        "imported and distributed by",
        "imported/distributed by",
        "imported by / importé par",
        "importé par / imported by",
        "importe par / imported by",
        "imported by",
        "importé par",
        "importe par",
        "importer",
        "imp by",
        "imp. by",
        "distribué par",
        "distribue par",
        "dist. par",
        "distributed by",
    ],
}

_MADE_IN_BY_RE = re.compile(
    r"\b(?:made|manufactured|produced)\s+in\s+(?!\s*(?:[A-Za-z.]+\s+){0,3}\b(?:marketed|m\.?k\.?t\.?d?\.?|distributed|packed|imported)\b)"
    r"[A-Za-z]{2,20}(?:\s+[A-Za-z]{1,15}){0,3}\s+by\b",
    re.IGNORECASE,
)

_PKG_MATERIAL_PRINTER_RE = re.compile(
    r"\b(?:pkg|packaging|pckg)\.?\s*(?:mtrl|mtr[il]|mat(?:erial)?)\.?\s*(?:mfd|mfg|manufactured)\.?\s*by\b",
    re.IGNORECASE,
)

def _build_alias_regex(alias: str) -> re.Pattern[str]:
    escaped = re.escape(alias)
    escaped = escaped.replace(r"\.\&", r"\.\s*&\s*")
    escaped = escaped.replace(r"\.\ ", r"\.\s*")
    escaped = escaped.replace(r"\ \&\ ", r"\s*&\s*")
    escaped = escaped.replace(r"\&", r"\s*&\s*")
    escaped = escaped.replace(r"\/", r"\s*/\s*")
    escaped = escaped.replace(r"\ ", r"\s+")
    return re.compile(rf"\b{escaped}\b", re.IGNORECASE)


_ENTITY_ALIAS_PATTERNS: Dict[str, List[Tuple[str, re.Pattern[str]]]] = {
    ent: (
        [("made in ... by", _MADE_IN_BY_RE)] if ent == "MANUFACTURER" else []
    )
    + [
        (alias, _build_alias_regex(alias))
        for alias in aliases
    ]
    for ent, aliases in ENTITY_ALIASES.items()
}

_ALPHA_RE = re.compile(r"[A-Za-z]")
_PRICE_PREFIX_RE = re.compile(
    r"^(?:m\.?\s*r\.?\s*p\.?|r\.?\s*s\.?|₹|inr)\s*[:.\-/]*\s*\d", re.IGNORECASE
)
_NUMERIC_CURRENCY_RE = re.compile(
    r"^\d+(?:\.\d+)?\s*(?:rs\.?|inr|/-)$", re.IGNORECASE
)
_MRP_TERM_RE = re.compile(
    r"\b(?:mrp|m\.r\.p|maximum\s+retail\s+price|retail\s+price)\b", re.IGNORECASE
)
_TAX_PHRASE_RE = re.compile(
    r"\bincl(?:usive|\.)?\s+of\s+all\s+taxes\b", re.IGNORECASE
)
_QTY_STANDALONE_RE = re.compile(
    r"^\d+(?:\.\d+)?\s*(?:mg|ml|g|gm|gms|kg|l|ltr|fl\s*oz|oz|tablets|capsules|tabs|caps|pack|pcs|pieces|units)\.?(?:\s*\(.*\))?$",
    re.IGNORECASE,
)
_QTY_PREFIX_RE = re.compile(
    r"^(?:net\s*(?:qty|quantity|weight|wt)|gross\s*(?:weight|wt))\b", re.IGNORECASE
)
_DATE_NUMERIC_RE = re.compile(r"^\d{1,2}[-/]\d{1,2}(?:[-/]\d{2,4})?$")
_DATE_MONTH_RE = re.compile(
    r"^(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*[\s.\-/]*\d{2,4}$",
    re.IGNORECASE,
)
_NON_ENTITY_TERMS = (
    "mfg date",
    "mfg. date",
    "manufacturing date",
    "date of manufacture",
    "date of packing",
    "exp date",
    "exp. date",
    "expiry date",
    "use before",
    "use by",
    "best before",
    "batch no",
    "lot no",
    "lic. no",
    "lic no",
    "license no",
    "licence no",
    "m.l. no",
    "ml no",
    "fssai",
    "country of origin",
    "product of",
    "produce of",
    "made in",
    "consumer care",
    "customer care",
    "nutritional information",
    "nutritional facts",
    "nutritional value",
    "nutritional values",
    "nutrition facts",
    "approximate values",
    "store in a ",
    "cool dry place",
    "cool and dry place",
    "retail package",
    "not for retail",
    "wholesale pack",
    "trademark",
    "registered trademark",
    "minimum thickness",
    "buyback price",
    "plastic packaging",
    "coding area",
    "when packed",
)
_URL_OR_PATH_ENTITY_RE = re.compile(
    r"(?:@|https?://|\bw{2,3}\.[A-Za-z0-9.-]+|\.(?:com|in|co\.in|org|net|eu|de|fr|shtml|html)(?:/|\b)|/[A-Za-z0-9_-]{2,}/)",
    re.IGNORECASE,
)
_INGREDIENTS_RE = re.compile(r"\bingredients\b\s*[:\-]?", re.IGNORECASE)

_CORP_SUFFIX_END_RE = re.compile(
    r"\b(?:pvt\.?\s*ltd|p\.?y\.?t\.?\s*ltd|private\s+limited|ltd|limited|llp|llc|l\.?l\.?c|"
    r"inc|corp|corporation|gmbh|ab|manufacturing|sdn\.?\s*bhd|sp\.?\s*z\.?\s*o\.?o|kgaa|"
    r"pte\.?\s*ltd|s\.?a\.?s|s\.?b\.?f|s\.?a\.?e|s\.?a\.?(?:/n\.?v\.?)?|b\.?v\.?)[\s.,;]*$",
    re.IGNORECASE,
)
_CORP_INDICATOR_RE = re.compile(
    r"\b(?:pvt|p\.?y\.?t|private|ltd|limited|llp|llc|inc|corp|corporation|co|company|gmbh|ab|"
    r"sdn|bhd|sp|kgaa|sas|sbf|pte|sae|"
    r"industries|enterprises|foods|pharma|healthcare|labs|laboratories|manufacturing|"
    r"products|consumer|beverages|dairy|mills|group|exports|imports|trading|"
    r"brands|bakers|agro|naturals|organics|packaging|solutions|traders|"
    r"distributors|works|india)\b",
    re.IGNORECASE,
)
_ADDRESS_HEAD_RE = re.compile(
    r"\b(?:p\.?\s*o\.?\s*box|plot|road|street|lane|sector|phase|industrial|area|nagar|"
    r"district|dist|pin|postal|al\s+ain|u\.?a\.?e\.?|jaipur|mumbai|delhi|bengaluru|bangalore|ahmedabad)\b",
    re.IGNORECASE,
)
_ADDRESS_NUM_PREFIX_RE = re.compile(r"^(?:f-\d+|no\.?\s*\d+|survey\b|\d+)", re.IGNORECASE)
_PIN_CODE_RE = re.compile(r"\b\d{5,6}\b")
_CONTACT_MARKER_RE = re.compile(
    r"(?:@|www\.|https?://|\b(?:email|e-mail|phone|tel|helpline|toll\s*free)\b|\+91)",
    re.IGNORECASE,
)
_STOPWORD_ONLY_ENTITY_RE = re.compile(
    r"^(?:read(?:\s+the)?|or|to|and|for|of|in|by|at|the|orto|write(?:\s+to)?|contact|"
    r"importer|manufacturer|marketer|packer|distributor|coding\s*area|refer|see|pack|"
    r"character(?:\(s\))?|characters?|first|last|following|unit|address|name|above|below|same)$",
    re.IGNORECASE,
)
_DOMESTIC_INDIA_RE = re.compile(
    r"\b(?:india|new\s+delhi|mumbai|bangalore|bengaluru|chennai|kolkata|gurugram|hyderabad|ahmedabad|pune|jaipur|noida|haridwar|silvassa|puducherry)\b|\b\d{6}\b",
    re.IGNORECASE,
)


def has_entity_alias(norm_text: str, entity_type: str) -> bool:
    """Return True if normalized text contains a declaration alias for entity_type."""
    if not norm_text:
        return False
    return any(pat.search(norm_text) for _, pat in _ENTITY_ALIAS_PATTERNS.get(entity_type, ()))


def is_valid_entity_value(val: str) -> bool:
    """Reject numeric, price, quantity, date, administrative, or boilerplate strings."""
    if not val:
        return False
    stripped = val.strip(" :;-\t\r\n")
    if not stripped or len(_ALPHA_RE.findall(stripped)) < 2:
        return False

    lower = stripped.lower()
    if (
        _PRICE_PREFIX_RE.match(stripped)
        or _NUMERIC_CURRENCY_RE.match(stripped)
        or _MRP_TERM_RE.search(lower)
        or _TAX_PHRASE_RE.search(lower)
    ):
        return False
    # "for mfg. unit address ..." points to another panel; it is not a company name.
    if re.match(r"(?:for|of)\s", stripped):
        return False
    # A long run of words with no "Ltd", "Foods" or similar is a sentence, not a name.
    if len(stripped.split()) > 8 and not _CORP_INDICATOR_RE.search(stripped):
        return False
    if _QTY_STANDALONE_RE.match(stripped) or _QTY_PREFIX_RE.match(lower):
        return False
    if _DATE_NUMERIC_RE.match(stripped) or _DATE_MONTH_RE.match(lower):
        return False
    if any(term in lower for term in _NON_ENTITY_TERMS) or _INGREDIENTS_RE.search(lower):
        return False
    if re.search(
        r"\b(?:read\s+(?:the\s+)?(?:first|last|1st)?\s*character|character\(s\)|characters?\s+(?:following|preceding|before|of|in)|code\s+following\b)",
        lower,
    ):
        return False
    if _URL_OR_PATH_ENTITY_RE.search(stripped):
        return False
    if _STOPWORD_ONLY_ENTITY_RE.match(stripped.rstrip(".,;:()")):
        return False
    # Reject leading numeric list items paired with packaging specs ("24. Minimum Thickness")
    if re.match(r"^\d{1,3}[.)\-]\s*(?:minimum|thickness|microns|store|keep|apply|warning|caution)\b", lower):
        return False
    # Reject bare legal suffix alone without a company name (e.g. "Pvt. Ltd.", "Limited", "LLC")
    without_suffix = _CORP_INDICATOR_RE.sub("", re.sub(r"\b(?:z\.?\s*o\.?\s*o\.?|k\.?g\.?a\.?a\.?|s\.?a\.?|b\.?v\.?)\b", "", stripped, flags=re.IGNORECASE))
    if len(_ALPHA_RE.findall(without_suffix)) < 2:
        return False
    return True


def ends_with_corporate_suffix(text: str) -> bool:
    """Return True when text already terminates with a complete corporate suffix."""
    return bool(text and _CORP_SUFFIX_END_RE.search(text.strip()))


def has_corporate_indicator(text: str) -> bool:
    """Return True if candidate entity text contains a business or corporate indicator."""
    return bool(text and _CORP_INDICATOR_RE.search(text))


_TRAILING_LEGAL_PART_RE = re.compile(
    r"^((?:manufacturing\s+(?:l\.?l\.?c\.?|pvt\.?\s*ltd\.?|private\s+limited|ltd\.?|limited|inc\.?)|"
    r"pvt\.?\s*ltd\.?|p\.?y\.?t\.?\s*ltd\.?|private\s+limited|pte\.?\s*ltd\.?|pty\.?\s*ltd\.?|"
    r"sdn\.?\s*bhd\.?|sp\.?\s*z\.?\s*o\.?o\.?|ag\s*&\s*co\.?\s*kgaa|kgaa|s\.?a\.?s\.?|s\.?b\.?f\.?|s\.?a\.?e\.?|"
    r"ltd\.?|limited|llp|llc|l\.?l\.?c\.?|inc\.?|corp\.?|corporation|plc|gmbh|ab|b\.?v\.?|ag|s\.?a\.?|co\.?\s*ltd\.?|manufacturing|sons|bros\.?))(?=$|[\s,;#/])(.*)$",
    re.IGNORECASE,
)

_INLINE_ADDR_AFTER_SUFFIX_RE = re.compile(
    r"(.*?\b(?:manufacturing\s+(?:l\.?l\.?c\.?|pvt\.?\s*ltd\.?|private\s+limited|ltd\.?|limited|inc\.?)|"
    r"pvt\.?\s*ltd\.?|p\.?y\.?t\.?\s*ltd\.?|private\s+limited|pte\.?\s*ltd\.?|pty\.?\s*ltd\.?|"
    r"sdn\.?\s*bhd\.?|sp\.?\s*z\.?\s*o\.?o\.?|kgaa|s\.?a\.?s\.?|s\.?b\.?f\.?|s\.?a\.?e\.?|"
    r"co\.?,?\s*ltd\.?|ltd\.?|limited|llp|llc|l\.?l\.?c\.?|inc\.?|corp\.?|corporation|plc|gmbh|ab|b\.?v\.?|manufacturing))(?=$|\s+(?:\(|#|\d+\b|(?:no\.?\s*\d|jalan\b|level\s+\d|f-\d|plot|survey|sy\.?|v\.?p\.?o\.?|tehsil|distt?\.?|po\b|"
    r"p\.?\s*o\.?\s*box|lic\.?\s*no|m\.?l\.?\s*no|fssai|regn|cin\b|packed\s+by|"
    r"sector|block|phase|road|rd\.?|street|st\.?|avenue|ave\.?|floor|flr\.?|ground|"
    r"building|bldg\.?|tower|wing|village|industrial|estate|park|near|opp|pin|postal|address|sk[lłt]adniki|ingredients)\b))",
    re.IGNORECASE,
)

_ABBR_PERIOD_RE = re.compile(r"\b(?:ltd|co|inc|corp|pvt|pte|pty|bros|st|bhd)\.$|z\.?\s*o\.?o\.$", re.IGNORECASE)
_LEADING_URL_OR_PREP_RE = re.compile(
    r"^(?:(?:(?:https?://)?w{2,3}\.[A-Za-z0-9.\-/]+\s+)+|"
    r"(?:/\s*(?:san\s+xuat\s+b[oơ]i|san\s+xuat\s+bot|nh[aáà]p\s+kh[aẩăa]u\s+b[oơở]?i|import[eé]e?\s+par|distribu[eé]e?\s+par)\b[^:]{0,20}[:\-]\s*)|"
    r"(?:(?:\d{6}\.\s*)?(?:M\.?\s*[A-Z]?-?\d+[A-Z]?/\d{4}\.\s*))|"
    r"(?:here(?:'s|\s+is)\s+)|"
    r"(?:(?:(?:read\s+(?:the\s+)?)+|(?:(?:first|last|1st)\s+character(?:\(s\))?\s*)|(?:(?:of\s+(?:the\s+)?)?code\s+following\s+[A-Za-z0-9()]+))[:.\-\s]*)+|"
    r"(?:[A-Z][a-z]+(?:\s+[a-z':]+){1,5}:\s*(?:Here(?:'s|\s+is)\s+)?(?=[A-Z]{2,}))|"
    r"(?:[.,:/\-\s©]+|(?:imported\s+by|import[eé]e?\s+par|distribu[eé]e?\s+par|par|by)\b\s*[:/\-]*\s*|(?:\([A-Z0-9]{1,3}\)|[A-Z]{1,3}\.|[A-Z]{1,3}\s*[-–])\s*)+)",
    re.IGNORECASE,
)
_CERT_OR_COPY_NOISE_RE = re.compile(
    r"(?:\s*\((?:an?\s+)?(?:iso|gmp|haccp|who)\b[^)]*\)|(?<=\S)\s+©.*|"
    r"\s*/[A-Z][A-Za-z0-9]+\s*$|"
    r"(?:\s+|(?=\s*&))&?\s*(?:toning|use\s+it\s+daily|after\s+cleansing|daily\s+in\s+your|spread\s+it)\b.*|"
    r"\s*\b(?:read\s+(?:the\s+)?(?:first|last\s+)?character|for\s+mfg\.?\s*unit\s+address|for\s+hand\s+wash|for\s+machine\s+wash|"
    r"before\s+use\b|if\s+irritation\b|apply\s+\d|directions?\s+to\s+use\b).*)",
    re.IGNORECASE,
)


def _strip_embedded_other_label(raw_suffix: str, entity_type: str) -> str:
    """Truncate entity suffix if a different declaration label begins inline."""
    earliest = len(raw_suffix)
    for m in match_field_labels(raw_suffix):
        if m.field != entity_type and m.start > 0:
            earliest = min(earliest, m.start)
    return raw_suffix[:earliest].strip(" \t:;-")


def _extract_company_span(raw_suffix: str) -> str:
    """Extract full company legal name while trimming subsequent address segments and boilerplate."""
    cleaned = _LEADING_URL_OR_PREP_RE.sub("", raw_suffix or "").strip()
    cleaned = _CERT_OR_COPY_NOISE_RE.sub("", cleaned).strip()
    # Stop before bilingual slash-glued headings ("... Co., LTD" or "Al Foah L /DateCrown")
    cleaned = re.sub(r"(?<=[A-Za-z0-9.,])\s*/\s*(?=[A-Z][a-z]+[A-Z][a-z]*\b)", "", cleaned)
    # Stop before usage prose sentence boundary after lowercase words (preserving "U.S.A.", "Sp. z o.o.")
    cleaned = re.sub(r"(?<=[a-z]{2})\.\s+(?:if|for|use|keep|store|apply|see)\b.*$", "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(
        r"\b(sdn\.?)\s+(?:private\s+limited|pvt\.?\s*ltd\.?)\b.*$",
        r"\1",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()
    parts = [p.strip() for p in cleaned.split(",") if p.strip()]
    if not parts:
        return ""

    assembled = parts[0]
    for nxt in parts[1:]:
        m_leg = _TRAILING_LEGAL_PART_RE.match(nxt)
        if m_leg:
            legal_tok = m_leg.group(1).strip()
            tail = m_leg.group(2).strip(" \t.,;-")
            assembled = f"{assembled}, {legal_tok}"
            # If the remainder starts an address like "#019" or "Plot 5", stop right after the legal suffix
            if tail:
                break
            continue
        break

    # Trim inline street address that directly follows a complete corporate suffix without comma
    m_inline = _INLINE_ADDR_AFTER_SUFFIX_RE.match(assembled)
    if m_inline and len(m_inline.group(1).strip()) >= 4:
        suffix_end = m_inline.end(1)
        trailing = assembled[suffix_end:]
        # Preserve trailing period when part of legal abbreviation ("Ltd.", "Inc.")
        if trailing.startswith(".") and not m_inline.group(1).endswith("."):
            assembled = assembled[:suffix_end + 1]
        elif trailing.strip():
            assembled = m_inline.group(1)

    # Fallback address / license keyword truncation when no legal suffix terminated earlier
    address_markers = [
        " f-", " plot ", " v.p.o", " vpo ", " tehsil ", " dist.", " road ", " area ", " industrial ", " nagar ", " jaipur ",
        " district ", " pin ", " postal ", " ground floor", " floor ", " building ",
        " village ", " sector ", " survey ", " sy. no", " #", " p.o. box", " po box", " lic. no", " lic no", " m.l. no", " fssai",
    ]
    for marker in address_markers:
        idx = assembled.lower().find(marker)
        if idx > 5:
            assembled = assembled[:idx]
            break

    val = re.sub(r"\s+", " ", assembled).strip(" \t,;-")
    val = _LEADING_URL_OR_PREP_RE.sub("", val).strip(" \t,;-")
    # Normalize minor safe OCR legal suffix typos ("Pyt Ltd" -> "Pvt. Ltd.", "Sp.zo.o." -> "Sp. z o.o.")
    val = re.sub(r"\bPyt\.?\s*Ltd\.?", "Pvt. Ltd.", val)
    val = re.sub(r"\bSp\.?\s*z\.?\s*o\.?\s*o\.?", "Sp. z o.o.", val, flags=re.IGNORECASE)
    # Remove stray trailing period after full words like "Private Limited." while preserving "Ltd."
    if val.endswith(".") and not _ABBR_PERIOD_RE.search(val):
        val = val[:-1].strip()
    return val


def can_continue_entity_name(current_text: str, next_line: str) -> bool:
    """Determine whether next_line plausibly continues a multiline company name."""
    if not current_text or not next_line or not next_line.strip():
        return False

    nxt_strip = next_line.strip()
    if nxt_strip.startswith("#"):
        return False

    # Allow continuation across comma ONLY when the next line starts with a legal suffix ("Ltd.", "Limited", etc.)
    if "," in current_text:
        if current_text.rstrip().endswith(",") and _TRAILING_LEGAL_PART_RE.match(nxt_strip):
            return True
        return False

    if ends_with_corporate_suffix(current_text):
        return False

    if detect_leading_label(nxt_strip) is not None or is_non_declaration_label(nxt_strip) is not None:
        return False

    if "©" in nxt_strip or re.search(r"\b(?:registered\s+)?trademarks?\b", nxt_strip, re.IGNORECASE):
        return False

    if _TRAILING_LEGAL_PART_RE.match(nxt_strip):
        return True

    next_head = nxt_strip.split(",")[0].strip(" :;-\t\r\n")
    if not is_valid_entity_value(next_head):
        return False

    next_norm = nxt_strip.lower()
    if any(has_entity_alias(next_norm, ent) for ent in ENTITY_ALIASES):
        return False

    head_lower = next_head.lower()
    if (
        _ADDRESS_HEAD_RE.search(head_lower)
        or _ADDRESS_NUM_PREFIX_RE.match(head_lower)
        or _PIN_CODE_RE.search(next_head)
        or _CONTACT_MARKER_RE.search(next_head)
    ):
        return False

    return True


def parse_entity_detailed(text: str, norm_text: str, entity_type: str) -> Dict[str, Any]:
    """Extract manufacturer and importer with completeness and label-tier metadata."""
    patterns = _ENTITY_ALIAS_PATTERNS.get(entity_type, [])

    pkg_spans = (
        [(pm.start(), pm.end()) for pm in _PKG_MATERIAL_PRINTER_RE.finditer(text or "")]
        if entity_type == "MANUFACTURER"
        else []
    )

    matched_alias = None
    matched_pattern = None
    match = None
    for alias, pat in patterns:
        for cand_m in pat.finditer(text or ""):
            if any(not (cand_m.end() <= ps or cand_m.start() >= pe) for ps, pe in pkg_spans):
                continue
            matched_alias = alias
            matched_pattern = pat
            match = cand_m
            break
        if matched_alias is not None:
            break

    if not matched_alias or matched_pattern is None or match is None:
        return {
            "status": "MISSING",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": "none",
            "completeness": 0.0,
            "reason": "packaging_material_manufacturer_excluded" if pkg_spans else "no_entity_label",
        }

    tier = "medium" if matched_alias in {"marketed by", "mktd by", "mktd. by", "distributed by"} else "strong"

    if match:
        raw_suffix = text[match.end():].strip(" :;-\n\r")

    if matched_alias in {"mfd under", "mfd. under", "producer"}:
        if matched_alias == "producer" and not re.search(r"\bproducer(?:\s*[:\-]|\s*,\s*(?:produttore|proizvod|v[yý]robc|gy[aá]rt|producent|fabrikant))", text or "", re.IGNORECASE):
            return {
                "status": "MISSING",
                "normalized_value": None,
                "normalized_unit": None,
                "raw_value": None,
                "label_tier": "none",
                "completeness": 0.0,
                "reason": "no_entity_label",
            }
        # Strip multilingual "Producer, Produttore, ..." comma-header list up to header colon or header newline
        if matched_alias == "producer":
            colon_m = re.match(r"^[^:\n]{0,90}:", raw_suffix)
            if colon_m:
                raw_suffix = raw_suffix[colon_m.end():].strip(" :;-\n\r")
            elif "\n" in raw_suffix and "," in raw_suffix.split("\n", 1)[0]:
                first_ln, rest_lns = raw_suffix.split("\n", 1)
                if re.search(r"\b(?:produttore|proizvod|v[yý]robc|gy[aá]rt|producent|fabrikant)\b", first_ln, re.IGNORECASE):
                    raw_suffix = rest_lns.strip(" :;-\n\r")
        else:
            by_match = re.search(r"\bby\b", raw_suffix, re.IGNORECASE)
            if by_match:
                raw_suffix = raw_suffix[by_match.end():].strip(" :;-\n\r")
            else:
                return {
                    "status": "MISSING",
                    "normalized_value": None,
                    "normalized_unit": None,
                    "raw_value": None,
                    "label_tier": tier,
                    "completeness": 0.0,
                    "reason": "mfd_under_without_by",
                }

    # Strip inline multi-role boilerplate between "Manufactured By" and actual company/next-line block
    # e.g. "Manufactured By and Contact Customer Service Executive at: VERSUNI..."
    raw_suffix = re.sub(
        r"^\s*(?:[,/&]*\s*(?:packed|mktd?\.?|marketed|distributed)\s*(?:by)?\b[,/]*\s*)*"
        r"(?:and\s+contact\s+consumer\s*/?\s*customer\s+(?:care|service)\s+(?:executive|officer|cell)?\s*(?:at|for)?|"
        r"and\s+contact\s+(?:customer|consumer)\s+(?:service|care)(?:\s+(?:executive|at))*\s*(?:at)?|"
        r"/?\s*for\s*consumer\s*complaints\s*contact(?:\s*[A-Za-z]*?\s*(?:consumer|customer)\s*care\s*(?:at)?)?)?\s*[:;/\-]*",
        "",
        raw_suffix,
        flags=re.IGNORECASE,
    ).strip(" :;-\n\r")
    if matched_alias in {"distributed by", "diedarkan oleh"}:
        has_imp_cue = bool(re.search(r"\b(?:import|importer|import[eé]e?|di{1,2}mport|nh[aáà]p\s+kh[aẩăa]u)\b", text or "", re.IGNORECASE))
        # Domestic "Marketed & Distributed By" in India or unlabeled "Distributed by:" lacking import cues is NOT an importer
        if not has_imp_cue and (
            _DOMESTIC_INDIA_RE.search(text or "")
            or entity_type == "IMPORTER"
        ):
            return {
                "status": "MISSING",
                "normalized_value": None,
                "normalized_unit": None,
                "raw_value": None,
                "label_tier": "none",
                "completeness": 0.0,
                "reason": "domestic_distributor_excluded",
            }

    raw_suffix = _strip_embedded_other_label(raw_suffix, entity_type)

    if raw_suffix and re.search(
        r"\b(?:read\s+(?:the\s+)?(?:first|last|1st)?\s*character|character(?:\(s\))?\s+(?:following|preceding|before|of|in)|of\s+the\s+code\s+following)\b",
        raw_suffix,
        re.IGNORECASE,
    ):
        return {
            "status": "UNCERTAIN",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": tier,
            "completeness": 0.0,
            "reason": f"coded_mfg_pointer_inline({matched_alias})",
        }

    if raw_suffix:
        lines = [ln.strip() for ln in re.split(r"[\r\n]+", raw_suffix) if ln.strip()]
        if lines:
            acc = lines[0]
            for next_line in lines[1:]:
                if not can_continue_entity_name(acc, next_line):
                    break
                if acc.rstrip().endswith(",") or next_line.startswith(","):
                    acc = f"{acc.rstrip()} {next_line.lstrip()}"
                else:
                    acc = f"{acc} {next_line}"
            raw_suffix = re.sub(r"\s+", " ", acc).strip()

        val = _extract_company_span(raw_suffix)
        if not is_valid_entity_value(val):
            return {
                "status": "UNCERTAIN",
                "normalized_value": None,
                "normalized_unit": None,
                "raw_value": None,
                "label_tier": tier,
                "completeness": 0.0,
                "reason": f"invalid_entity_value({matched_alias})",
            }
        val_norm = val.title() if val.islower() or val.isupper() else val
        comp = 1.9 if ends_with_corporate_suffix(val_norm) else (1.5 if has_corporate_indicator(val_norm) else 1.0)
        return {
            "status": "FOUND",
            "normalized_value": val_norm,
            "normalized_unit": None,
            "raw_value": val,
            "label_tier": tier,
            "completeness": comp,
            "reason": f"entity_alias={matched_alias}",
        }

    return {
        "status": "UNCERTAIN",
        "normalized_value": None,
        "normalized_unit": None,
        "raw_value": None,
        "label_tier": tier,
        "completeness": 0.0,
        "reason": f"label_only_no_value({matched_alias})",
    }


def extract_entity_address(text: str, entity_type: str) -> Optional[str]:
    """Extract the complete street/city address following an entity's company name."""
    if not text:
        return None
    norm = text.lower()
    res = parse_entity_detailed(text, norm, entity_type)
    if res["status"] != "FOUND" or not res["raw_value"]:
        return None

    company = str(res["raw_value"])
    idx = text.find(company)
    if idx == -1:
        m_c = re.search(re.escape(company), text, re.IGNORECASE)
        if not m_c:
            return None
        after_company = text[m_c.end():]
    else:
        after_company = text[idx + len(company):]

    after_company = _strip_embedded_other_label(after_company, entity_type)
    # Stop before license / non-declaration section lines
    lines = [ln.strip() for ln in re.split(r"[\r\n]+", after_company) if ln.strip()]
    kept: List[str] = []
    for ln in lines:
        if detect_leading_label(ln) is not None or is_non_declaration_label(ln) is not None:
            break
        cleaned = ln.strip(" \t,;:-")
        if cleaned:
            kept.append(cleaned)

    if not kept:
        return None
    joined = ", ".join(p.rstrip(",") for p in kept)
    joined = re.sub(r"\s*,\s*,+", ", ", joined)
    joined = re.sub(r"\s+", " ", joined).strip(" \t,;-")
    if len(re.findall(r"[A-Za-z]", joined)) < 4:
        return None
    return joined


# Six digits, optionally split 3+3, that are not part of a longer spaced number such as a phone.
_POSTAL_PIN_RE = re.compile(r"(?<!\d)(?<!\d{3}\s)[1-9]\d{2}\s?\d{3}(?!\s?\d)")
_ADDRESS_STOP_RE = re.compile(
    r"www\.|https?:|@|\bfollow\s+us\b|\bfssai\b|\b(?:lic|licen[cs]e)\b|\bm\.?\s?l\.?\s*no|"
    r"\b(?:customer|consumer)\b|\bfor\s+(?:any|feedback|queries)\b|\btrade\s?marks?\b",
    re.IGNORECASE,
)


def extract_postal_address(text: str, name: str) -> Optional[str]:
    """Return the postal address printed directly after a company name, or None when unsure.

    An address is accepted only if it carries a PIN code or names India, so that a
    sentence following the name is never stored as an address.
    """
    start = (text or "").find(name or "")
    if not name or start < 0:
        return None
    kept: List[str] = []
    pin_seen = False
    for line in re.split(r"[\r\n]+", text[start + len(name):]):
        line = line.strip(" \t;:-").lstrip(",. ")
        if not line.strip(","):
            continue
        if pin_seen and not (len(line) <= 30 and re.search(r"\bindia\b", line, re.IGNORECASE)):
            break
        if detect_leading_label(line) is not None or is_non_declaration_label(line) is not None:
            break
        stop = _ADDRESS_STOP_RE.search(line)
        if stop:
            line = line[:stop.start()].rstrip(" \t;:-")
        if line:
            kept.append(line)
            pin_seen = pin_seen or bool(_POSTAL_PIN_RE.search(line))
        if stop:
            break
    # A printed line break is not a comma: keep only the punctuation on the package.
    address = re.sub(r"\s+", " ", " ".join(kept)).strip(" .,")
    if not (_POSTAL_PIN_RE.search(address) or re.search(r"\bindia\b", address, re.IGNORECASE)):
        return None
    return address
