"""Centralized token-aware declaration label lexicon and matching helpers.

Replaces scattered, duplicated substring alias lists across individual parsers
with boundary-aware patterns so field classification, section boundary detection,
and label-to-value stripping stay consistent across the extraction pipeline.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class LabelPattern:
    field: str
    alias_name: str
    pattern: re.Pattern[str]
    tier: str = "strong"  # "strong" | "medium"


@dataclass(frozen=True)
class LabelMatch:
    field: str
    alias: str
    tier: str
    start: int
    end: int
    is_leading: bool
    value_text: str


def _c(expr: str) -> re.Pattern[str]:
    return re.compile(expr, re.IGNORECASE)


_DURATION_START_LA = (
    r"(?:\b|(?=\d|"
    r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|"
    r"twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|within)\b)|(?=\s*[:\-]|\s+(?:see|refer)\b))"
)

# Ordered from most specific to shortest within each field.
FIELD_LABEL_PATTERNS: Tuple[LabelPattern, ...] = (
    # --- MANUFACTURING_DATE (matched before MANUFACTURER / PACKED_BY_BOUNDARY on ambiguous tokens) ---
    LabelPattern(
        "MANUFACTURING_DATE",
        "month & year of manufacture",
        _c(r"\bmonth\s*(?:&|and|/)\s*year\s*(?:of|\s+of\s+)\s*(?:manufactur(?:e|ing)|mfg|mfd|packing|packaging|pkd)\b"),
        "strong",
    ),
    LabelPattern(
        "MANUFACTURING_DATE",
        "date of manufacture",
        _c(r"(?<!from\s)(?<!from\sthe\s)\bdate\s+of\s+(?:manufacture|manufacturing|mfg\.?|mfd\.?|packing|packaging|pkd\.?)\b"),
        "strong",
    ),
    LabelPattern(
        "MANUFACTURING_DATE",
        "month of manufacture",
        _c(r"\bmonth\s+of\s+(?:manufacture|manufacturing|packing|packaging)\b"),
        "strong",
    ),
    LabelPattern(
        "MANUFACTURING_DATE",
        "manufacturing date",
        _c(r"\b(?:manufacturing|manufacture|packing|packaging)\s+date\b"),
        "strong",
    ),
    LabelPattern(
        "MANUFACTURING_DATE",
        "manufactured on",
        _c(r"\b(?:manufactured|packed|pkd\.?)\s+on\b"),
        "strong",
    ),
    LabelPattern(
        "MANUFACTURING_DATE",
        "mfg date",
        _c(r"(?:#\s*)?\bm\.?[filng]\.?g\.?\s*(?:&|and)?\s*(?:date|dt\.?)\b|\bm\.?g\.?\s*(?:&|and)?\s*(?:date|dt\.?)\b"),
        "strong",
    ),
    LabelPattern(
        "MANUFACTURING_DATE",
        "date of mfg",
        _c(r"\bdate\s+of\s+(?:m\.?f\.?g\.?|m\.?f\.?d\.?|manufacture|manufacturing)\b"),
        "strong",
    ),
    LabelPattern(
        "MANUFACTURING_DATE",
        "mfd date",
        _c(r"(?:#\s*)?\bm\.?f\.?d\.?\s*(?:&|and)?\s*(?:date|dt\.?)\b"),
        "strong",
    ),
    LabelPattern(
        "MANUFACTURING_DATE",
        "mfg date pointer",
        _c(r"(?:[#*]\s*)?\bm\.?f\.?d\.?(?=\s*[.,&]|\s*$)|\b(?:m\.?[filng]\.?g\.?|m\.?f\.?d\.?|m\.?g\.?|pkd\.?)\s*(?:date|dt\.?)?(?=\s*[.,]?\s*(?:&|and|/)\s*(?:use\s+before|use\s+by|best\s+before|exp))"),
        "strong",
    ),
    LabelPattern(
        "MANUFACTURING_DATE",
        "pkd date",
        _c(r"\bpkd\.?\s*(?:date|dt\.?)\b|\bpkd\.?\s+on\b"),
        "strong",
    ),
    LabelPattern(
        "MANUFACTURING_DATE",
        "production date",
        _c(r"\b(?:production|prod\.?)\s*(?:date|dt\.?)\b|\bp\.?d\.?(?=\s*[:.\-]?\s*\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})"),
        "strong",
    ),
    LabelPattern(
        "MANUFACTURING_DATE",
        "mfg/mfd/pkd",
        _c(r"\b(?:m\.?f\.?[cg]\.?|m\.?f\.?d\.?|mfgd\.?|pkd\.?)(?!\s*(?:(?:&|and|/)\s*(?:m\.?k\.?t\.?d?\.?|marketed|packed|pkd\.?)\s*)?(?:by|under|in|for|at|lic\.?|license|licence|unit)\b)(?=\s*[:\-/.]|\s+(?:\d|[a-z]{3,9}\b|\bon\b))"),
        "medium",
    ),
    LabelPattern(
        "MANUFACTURING_DATE",
        "mf",
        _c(r"\bm\.?f\.?\s*(?:date|dt\.?)\b|\bm\.?f\.?(?=\s*[:\-/]?\s*(?:\d|[a-z]{3,9}\s+\d))"),
        "medium",
    ),
    LabelPattern(
        "MANUFACTURING_DATE",
        "dom/dop",
        _c(r"\b(?:d\.?o\.?m\.?|d\.?o\.?p\.?)\b(?=\s*[:\-/]|\s+\d)"),
        "medium",
    ),
    LabelPattern(
        "MANUFACTURING_DATE",
        "p:",
        _c(r"(?:^|(?<=\s))p(?=\s*[:.]\s*\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})"),
        "medium",
    ),

    # --- EXPIRY_DATE ---
    LabelPattern(
        "EXPIRY_DATE",
        "date of expiry",
        _c(r"\bdate\s+of\s+(?:expiry|expiration|exp\.?)\b"),
        "strong",
    ),
    LabelPattern(
        "EXPIRY_DATE",
        "expiry date",
        _c(r"\b(?:expiry|expiration)\s*(?:date|dt\.?)?\b"),
        "strong",
    ),
    LabelPattern(
        "EXPIRY_DATE",
        "best before",
        _c(rf"\bbe[st]t\s*(?:before|if\s+used\s+by|by){_DURATION_START_LA}"),
        "strong",
    ),
    LabelPattern(
        "EXPIRY_DATE",
        "use before/by",
        _c(rf"\b(?:use|consume)\s+(?:before|by){_DURATION_START_LA}"),
        "strong",
    ),
    LabelPattern(
        "EXPIRY_DATE",
        "valid till",
        _c(r"\bvalid\s+(?:up\s*to|upto|till|until)\b"),
        "strong",
    ),
    LabelPattern(
        "EXPIRY_DATE",
        "exp date",
        _c(r"\be\.?x\.?p\.?\s*(?:date|dt\.?)\b"),
        "strong",
    ),
    LabelPattern(
        "EXPIRY_DATE",
        "exd/ed",
        _c(r"\b(?:e\.?x\.?d\.?|e\.?d\.?)(?=\s*[:.\-]?\s*\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\s*[:.\-]\s*\d{1,2}[-/.]\d{2,4}(?![0-9.])|\s+\d{1,2}\s+\d{4})"),
        "strong",
    ),
    LabelPattern(
        "EXPIRY_DATE",
        "e0",
        _c(r"\be0(?=\s*[:.\-]?\s*\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})"),
        "medium",
    ),
    LabelPattern(
        "EXPIRY_DATE",
        "shelf life",
        _c(r"\bshelf\s+life\b"),
        "medium",
    ),
    LabelPattern(
        "EXPIRY_DATE",
        "best before end",
        _c(r"\bbest\s+before\s+end\b"),
        "strong",
    ),
    LabelPattern(
        "EXPIRY_DATE",
        "exp",
        _c(r"\b(?:e\.?x\.?p\.?|b\.?b\.?e\.?|b\.?b\.?)(?=\s*[:\-/.]|\s+(?:\d|end|within|[a-z]{3,9}\b))"),
        "medium",
    ),
    LabelPattern(
        "EXPIRY_DATE",
        "e:",
        _c(r"(?:^|(?<=\s))e(?=\s*[:.]\s*\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})"),
        "medium",
    ),

    # --- COUNTRY_OF_ORIGIN (matched before MANUFACTURER so "manufactured in" -> ORIGIN) ---
    LabelPattern(
        "COUNTRY_OF_ORIGIN",
        "country of origin",
        _c(r"\bcountry\s*of\s*origin\b"),
        "strong",
    ),
    LabelPattern(
        "COUNTRY_OF_ORIGIN",
        "made in",
        _c(
            r"\bmade\s+in\b|\bmade\s*in(?=\s*(?:p\.?r\.?c|china|india|bharat|u\.?s\.?a|u\.?k|u\.?a\.?e|"
            r"france|germany|vietnam|japan|korea|turkey|poland|malaysia|thailand|indonesia|"
            r"singapore|taiwan|spain|italy|switzerland|netherlands|canada|australia|brazil|mexico)\b)"
        ),
        "strong",
    ),
    LabelPattern(
        "COUNTRY_OF_ORIGIN",
        "manufactured in",
        _c(r"\b(?:manufactured|produced|packed|assembled)\s+in\b"),
        "strong",
    ),
    LabelPattern(
        "COUNTRY_OF_ORIGIN",
        "product of",
        _c(r"\b(?:product|produce)\s*of(?=\s+[A-Za-z]|\s*(?:india|china|usa|france|germany))"),
        "strong",
    ),
    LabelPattern(
        "COUNTRY_OF_ORIGIN",
        "origin",
        _c(r"\borigin\b(?=\s*[:\-])"),
        "medium",
    ),

    # --- MANUFACTURER ---
    LabelPattern(
        "MANUFACTURER",
        "manufactured & marketed by",
        _c(r"\bmanufactured\s*(?:&|and|/)\s*marketed\s+by\b"),
        "strong",
    ),
    LabelPattern(
        "MANUFACTURER",
        "manufactured & packed by",
        _c(r"\bmanufactured\s*(?:&|and|/)\s*(?:packed|pkd\.?)\s+by\b"),
        "strong",
    ),
    LabelPattern(
        "MANUFACTURER",
        "manufactured by",
        _c(r"\bm[ae][mn]u[fil]?actured\s+by\b"),
        "strong",
    ),
    LabelPattern(
        "MANUFACTURER",
        "manufacturer",
        _c(r"\b(?:name\s+(?:&|and)\s+address\s+of\s+(?:the\s+)?)?manufacturer(?:\s+name)?\b"),
        "strong",
    ),
    LabelPattern(
        "MANUFACTURER",
        "mfg/mfd by",
        _c(r"\b(?:m\.?f\.?g\.?d?\.?|m\.?f\.?d\.?|mfgd\.?|man\.?)\s*(?:(?:&|and|/)\s*(?:m\.?k\.?t\.?d?\.?|marketed|p\.?k\.?d\.?|packed)\s*\.?\s*)?by\b"),
        "strong",
    ),
    LabelPattern(
        "MANUFACTURER",
        "produced by",
        _c(r"\b(?:produced|made|formulated|bottled|prepared)\s+by\b|\bproducer(?=\s*[:\-]|\s*,\s*(?:produttore|proizvod|v[yý]robc|gy[aá]rt|producent|fabrikant))"),
        "strong",
    ),

    # Packed-by text delimits adjacent declarations without producing a field.
    LabelPattern(
        "PACKED_BY_BOUNDARY",
        "packed & marketed by",
        _c(r"\b(?:packed|packaged|pkd\.?)\s*(?:&|and|/)\s*marketed\s+by\b"),
        "strong",
    ),
    LabelPattern(
        "PACKED_BY_BOUNDARY",
        "packed by",
        _c(r"\b(?:re-?packed|packed|packaged|pkd\.?)\s+by\b"),
        "strong",
    ),
    LabelPattern(
        "PACKED_BY_BOUNDARY",
        "packer",
        _c(r"\bpacker\b"),
        "strong",
    ),

    # --- IMPORTER ---
    LabelPattern(
        "IMPORTER",
        "diimport oleh",
        _c(r"\bdi{1,2}mport\s*(?:dan\s*diedarkan\s*)?oleh\b"),
        "strong",
    ),
    LabelPattern(
        "IMPORTER",
        "imported & marketed by",
        _c(r"\bimported\s*(?:&|and|/)\s*(?:marketed|packed|distributed)\s+by\b|&\s*distributed\s+by\s*/\s*nh[aáà]p\s+kh[aẩăa]u\b"),
        "strong",
    ),
    LabelPattern(
        "IMPORTER",
        "imported by",
        _c(r"\bimported\s+by(?:\s*/\s*import[eé]e?\s+par)?\b|\b(?:import[eé]e?\s+par|distribu[eé]e?\s+par|dist\.?\s*par)(?:\s*/\s*imported\s+by)?\b"),
        "strong",
    ),
    LabelPattern(
        "IMPORTER",
        "importer",
        _c(r"\bimporter\b"),
        "strong",
    ),
    LabelPattern(
        "IMPORTER",
        "distributed by",
        _c(r"\b(?:distributed|marketed\s*(?:&|and)\s*distributed)\s+by\b|\bdistributor\b(?=\s*[:\-])"),
        "medium",
    ),

    # --- PRODUCT_NAME ---
    LabelPattern(
        "PRODUCT_NAME",
        "generic name of commodity",
        _c(r"\b(?:generic\s+name\s+of\s+(?:the\s+)?commodity|common\s+(?:or\s+)?generic\s+name|name\s+of\s+(?:the\s+)?(?:product|commodity))\b"),
        "strong",
    ),
    LabelPattern(
        "PRODUCT_NAME",
        "product name",
        _c(r"\b(?:product|item|commodity|article)\s+name\b"),
        "strong",
    ),
    LabelPattern(
        "PRODUCT_NAME",
        "commodity",
        _c(r"\bcommodity\b(?=\s*[:\-])"),
        "strong",
    ),
    LabelPattern(
        "PRODUCT_NAME",
        "content label",
        _c(r"(?<!net\s)\bcontents?\b(?=\s*[:\-]\s*(?!\s*(?:[e℮]\s*)?\d+(?:[.,]\d+)?\s*(?:mg|ml|cl|g|gm|gms|kg|l|lt|ltr|pcs|nos|units?|tablets?|tabs|caps)\b)[A-Za-z0-9\"'\s&\-/]*[A-Za-z]{2,}\s+[A-Za-z0-9\-/]*[A-Za-z]{2,})"),
        "strong",
    ),

    # --- NET_QUANTITY ---
    LabelPattern(
        "NET_QUANTITY",
        "net quantity",
        _c(r"\bnet\s*(?:quantity|qty\.?|wt\.?|weight|vol\.?|volume|contents?)\b|\bnet\s*wt\.?(?=\s*\d|\s|$)"),
        "strong",
    ),
    LabelPattern(
        "NET_QUANTITY",
        "quantity",
        _c(r"\b(?:quantity|qty\.?|net\s+cnt\.?)\b(?=\s*[:\-]|\s+\d)"),
        "strong",
    ),
    LabelPattern(
        "NET_QUANTITY",
        "pack contents",
        _c(r"\b(?:contents|pack\s+size|package\s+contents|volume\s+net|poids\s+net|contenu\s+net|netto\s*(?:inhalt|gew{1,2}icht)|letoinhalt|peso\s+net{1,2}o)\b(?=\s*[:\-/]|\s+\d)"),
        "medium",
    ),

    # --- MRP ---
    LabelPattern(
        "MRP",
        "maximum retail price",
        _c(r"\b(?:maximum|max\.?)\s+retai?l+\s+(?:sale\s+)?price\b"),
        "strong",
    ),
    LabelPattern(
        "MRP",
        "mrp",
        _c(r"\bm\.?\s*r\.?\s*p\.?\b"),
        "strong",
    ),
    LabelPattern(
        "MRP",
        "hrp",
        _c(r"\bh\.?\s*r\.?\s*p\.?\b(?=\s*[:.\-]?\s*(?:rs\.?|inr|₹|\d))"),
        "medium",
    ),
    LabelPattern(
        "MRP",
        "retail price",
        _c(r"\b(?:retai?l+\s+sale\s+price|retai?l+\s+price|r\.?s\.?p\.?)\b"),
        "strong",
    ),
    LabelPattern(
        "MRP",
        "inclusive of all taxes",
        _c(r"\binclusiv[ea]\s+of\s+all\s+taxes\b(?=\s*[:.\-]?\s*(?:rs\.?|inr|₹|s\.\d|r\d|\d))"),
        "medium",
    ),
    LabelPattern(
        "MRP",
        "unit price label",
        _c(r"(?<!buyback\s)(?<!buy-back\s)(?<!unit\s)(?<!sale\s)\bprice\b(?=\s*[:\-]?\s*(?:rs\.?|inr|₹|\d))"),
        "medium",
    ),

    # --- CONSUMER_CARE ---
    LabelPattern(
        "CONSUMER_CARE",
        "for consumer complaints contact",
        _c(
            r"\b(?:in\s+case\s+of|for)\s+(?:any\s+)?(?:(?:consumer|customer)\s+"
            r"(?:information|complaints?|queries|grievances|feedback|care)"
            r"|product\s+information\s*(?:/|&|and|or)\s*(?:complaints?|queries|feedback)"
            r"|(?:complaints?|queries|grievances|feedback|care))"
            r"(?:\s*(?:/|&|and|or)\s*(?:information|complaints?|queries|grievances|feedback|suggestions?))?"
            r"(?:\s*,?\s*(?:please\s+)?(?:contact|write(?:\s+\([^)]{0,40}\))?))?\b"
        ),
        "strong",
    ),
    LabelPattern(
        "CONSUMER_CARE",
        "info/questions",
        _c(r"\b(?:info(?:rmation)?|questions?(?:\s*(?:/|or|&)\s*comments?)?|inquiries)\b(?=\s*[:\-]\s*(?:\+?\d|1[\s\-]?8|www\.|https?://|[A-Za-z0-9._%+-]+@))"),
        "strong",
    ),
    LabelPattern(
        "CONSUMER_CARE",
        "service consommateurs",
        _c(r"\b(?:service\s+consommateurs?|servicio\s+al\s+consumidor|pour\s+toutes\s+demandes?)\b"),
        "strong",
    ),
    LabelPattern(
        "CONSUMER_CARE",
        "consumer care",
        _c(r"\b(?:the\s+)?(?:consumer|customer)\s*(?:care|complaints?|service|support|relations|helpline|queries|grievance\s+cell)\b|\bcare\s+(?:executive|officer|manager|cell|desk)\b"),
        "strong",
    ),
    LabelPattern(
        "CONSUMER_CARE",
        "complaints / queries",
        _c(r"\b(?:complaints?\s*(?:/|&|and)\s*queries|quer(?:y|ies)\s*/\s*(?:feedback|feedba[a-z]{2,4}|suggestions?)|consumer\s+cell|helpline)\b"),
        "strong",
    ),
    LabelPattern(
        "CONSUMER_CARE",
        "toll free",
        _c(r"\bt[ao]ll[\s-]*free(?:\s*(?:no\.?|number|helpline))?(?=\s*[:\-]|\s+\d)"),
        "strong",
    ),
    LabelPattern(
        "CONSUMER_CARE",
        "feedback",
        _c(r"\b(?:feedback|complaints?|queries)\b(?=\s*[:\-])"),
        "medium",
    ),
)

# Contact sub-fields that are valid continuations INSIDE an active CONSUMER_CARE section,
# but should stop unrelated sections (like Manufacturer / Importer).
CONSUMER_SUBLABEL_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("PHONE", _c(r"^(?:(?:or|and)\s+)?(?:phone(?:\s+no\.?)?|tel(?:\.?|ephone)?|ph\.?|call(?:\s+us(?:\s+at)?)?|toll[\s-]*free(?:\s+no\.?|number)?|mob(?:ile)?(?:\s+no\.?)?|helpline)\b")),
    ("EMAIL", _c(r"^(?:(?:or|and)\s+)?e-?ma[il]{1,2}(?:\s+address|\s+us(?:\s+at)?|\s+id)?\b|^(?:or\s+)?mail\b")),
    ("WEBSITE", _c(r"^(?:(?:or|and)\s+)?(?:visit\s+us\s+at|website|web|url)\b")),
    ("ADDRESS", _c(r"^(?:address|registered\s+address|office\s+address)\b(?=\s*[:\-])")),
    ("CONTACT_PERSON", _c(r"^(?:manager\s*,?\s*(?:customer|consumer)\s+care|(?:the\s+)?(?:consumer|customer)\s+(?:care|service|relations)\s+(?:executive|officer|manager|cell))\b")),
)

# Explicit non-declaration package headers/sections used for section segmentation
# and preventing multiline field spillover.
OTHER_SECTION_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("UNIT_SALE_PRICE", _c(r"\b(?:unit\s+sale(?:\s+price)?|unit\s+price|price\s+per\s+(?:ml|g|gm|kg|l|unit|pc|tablet))\b")),
    ("MARKETER", _c(r"\b(?:marketed|m\.?k\.?t\.?d?\.?|mkg\.?)\s+by\b|\b(?:lic\.?\s*user|licensee|brand\s+owner|regd\.?\s*office)\b")),
    ("REGN_EPR", _c(r"\b(?:(?:h[iu]l|cpcb|pcb)\s+)?regn\.?\s*n[o0]\.?|\bregistration\s+n[o0]\.?")),
    ("COSMREC", _c(r"\beda\s+nn\b|\bcosmrec[a-z0-9]*")),
    ("RDA_NUTR", _c(r"(?:\b(?:rda|kcal|mcg)\b|\d+(?:\.\d+)?%)")),
    ("PRODUCT_INFO", _c(r"\bproduct\s+information\b(?:\s*[:\-]|\s*$)")),
    ("PRODUCT_MODEL", _c(r"\b(?:product\s+model|model\s*(?:no\.?|name|code)?)\b(?=\s*[:\-])")),
    ("COLOUR", _c(r"\bcolou?r\b(?=\s*[:\-])")),
    ("CONTAINS", _c(r"\b(?:\d+\s+(?:unit|pcs?|pack)\s+)?contains\b(?=\s*[:\-])")),
    ("SERIAL_SKU", _c(r"\b(?:s/?n|serial\s*(?:no\.?|number)?|sku|ean|upc|part\s+no\.?|item\s+code|article\s+no\.?)\b(?=\s*[:\-])")),
    ("WEBSITE_INFO", _c(r"\b(?:for\s+further\s+information|please\s+go\s+to)\b")),
    ("PLASTIC_WASTE", _c(r"\b(?:buyback\s+price|plastic\s+(?:thickness|packaging)|minimum\s+thickness\s+of\s+the\s+packaging|microns)\b")),
    ("BATCH_LOT", _c(r"\b(?:batch\s*(?:no\.?|code|id)?|lot\s*(?:no\.?|code)?)\b(?=\s*[:\-]|\s+no\b)")),
    ("NUTRITION", _c(r"\b(?:nutritional?\s*(?:information|in[ft]o\w*|facts|value|table|panel)|typical\s+values|tpical\w*\s+per|serving\s+size|(?:per|pour|pro|por|voor|par)\s+100\s*(?:g|ml|cl)|per\s+serve|analyse\s*\(\s*mg\s*/\s*l\s*\)|composition\s+min[eé]rale|r[eé]sidu\s+sec)\b")),
    ("INGREDIENTS", _c(r"\b(?:key\s+|active\s+|inactive\s+)?ingredients?(?:\s+per\s+[^:\r\n]{1,35})?\b(?:\s*[:\-]|\.(?=\s*[A-Za-z])|\s*$)")),
    ("COMPOSITION", _c(r"\b(?:composition|active\s+ingredients?|each\s+(?:tablet|capsule|ml|5\s*ml|g)\s+contains)\b")),
    ("DIRECTIONS", _c(r"\b(?:directions?\s+(?:to|for)\s+use|direction\s+to\s+use|how\s+to\s+use|usage|dosage|method\s+of\s+use|indications?)\b(?=\s*[:\-]|\b)")),
    ("STORAGE", _c(r"\b(?:storage|store\s+(?:in\s+a|below|cool)|keep\s+(?:in\s+a\s+|at\s+room)|protect\s+from)\b")),
    ("WARNINGS", _c(r"\b(?:warnings?|cautions?|keep\s+out\s+of\s+reach|allergy\s+advice|schedule\s+[gh]|not\s+recommended|for\s+external\s+use\s+only)\b")),
    ("LICENSE", _c(r"\b(?:fssai|mfg\.?\s*lic\.?|m\.?l\.?\s*no\.?|lic\.?\s*no\.?|cpcb\s+regn\.?|pcb\s+no\.?|bis\s+no\.?|r-\d{6,})\b")),
)


def _leading_offset_ok(text: str, start: int) -> bool:
    prefix = text[:start].strip(" \t\r\n-•*|,.:;()[]")
    return len(prefix) == 0


def match_field_labels(text: str) -> List[LabelMatch]:
    """Return all non-overlapping declaration label matches sorted by start offset."""
    if not text:
        return []

    raw_hits: List[Tuple[int, int, int, LabelPattern]] = []
    # Tier rank for sorting overlaps: prefer earlier, then longer, then stronger
    tier_rank = {"strong": 0, "medium": 1}
    for lp in FIELD_LABEL_PATTERNS:
        for m in lp.pattern.finditer(text):
            raw_hits.append((m.start(), -(m.end() - m.start()), tier_rank.get(lp.tier, 2), lp))

    raw_hits.sort(key=lambda item: (item[0], item[1], item[2]))

    selected: List[LabelMatch] = []
    occupied_end = -1
    for start, neg_len, _, lp in raw_hits:
        end = start - neg_len
        if start < occupied_end:
            continue
        occupied_end = end
        raw_after = text[end:].lstrip(" \t:;-–—.")
        is_lead = _leading_offset_ok(text, start)
        selected.append(
            LabelMatch(
                field=lp.field,
                alias=lp.alias_name,
                tier=lp.tier,
                start=start,
                end=end,
                is_leading=is_lead,
                value_text=raw_after,
            )
        )
    return selected


def is_non_declaration_label(text: str) -> Optional[str]:
    """Return the non-declaration section tag if *text* begins with one."""
    if not text:
        return None
    stripped = text.strip()
    for tag, pat in OTHER_SECTION_PATTERNS:
        m = pat.search(stripped)
        if m and _leading_offset_ok(stripped, m.start()):
            return tag
    return None


def is_consumer_sublabel(text: str) -> Optional[str]:
    """Return sub-label tag (PHONE/EMAIL/CONTACT_PERSON) if *text* begins with one."""
    if not text:
        return None
    stripped = text.strip()
    for tag, pat in CONSUMER_SUBLABEL_PATTERNS:
        if pat.search(stripped):
            return tag
    return None


def detect_leading_label(text: str) -> Optional[LabelMatch]:
    """Return the declaration LabelMatch that starts *text*, if any.

    If a non-declaration section header (such as ``Product Model:`` or ``Contains:``)
    starts the text earlier or more specifically than any declaration label, return None.
    """
    if not text:
        return None
    matches = match_field_labels(text)
    leading = [m for m in matches if m.is_leading]
    if not leading:
        return None
    best = leading[0]

    stripped = text.strip()
    for tag, pat in OTHER_SECTION_PATTERNS:
        m = pat.search(stripped)
        if m and _leading_offset_ok(stripped, m.start()):
            # Non-declaration header starts at same position or covers longer prefix
            if m.end() >= best.end:
                return None
    return best


def has_field_label(text: str, field_name: str) -> bool:
    """Return True if *text* contains a recognized label for *field_name*."""
    return any(m.field == field_name for m in match_field_labels(text))


def get_field_label_matches(text: str, field_name: str) -> List[LabelMatch]:
    """Return all LabelMatch items for *field_name* inside *text*."""
    return [m for m in match_field_labels(text) if m.field == field_name]


def strip_after_label(text: str, field_name: str) -> Optional[Tuple[str, LabelMatch]]:
    """Strip up through the first label for *field_name* and stop before any other section label."""
    matches = match_field_labels(text)
    target = next((m for m in matches if m.field == field_name), None)
    if target is None:
        return None

    # Find the earliest subsequent label (declaration label of different field,
    # or non-declaration section label like Product Model:, Colour:, Email: when not CONSUMER_CARE)
    cut_pos = len(text)
    for m in matches:
        if m.start > target.end and m.field != field_name:
            # Allow CONSUMER_CARE to keep embedded Consumer Care / Phone / Email on same line
            if field_name == "CONSUMER_CARE" and m.field == "CONSUMER_CARE":
                continue
            cut_pos = min(cut_pos, m.start)

    tail = text[target.end:cut_pos]
    for tag, pat in OTHER_SECTION_PATTERNS:
        # Don't truncate consumer care at website unless followed by unrelated sections
        if field_name == "CONSUMER_CARE" and tag in ("WEBSITE_INFO",):
            continue
        other_m = pat.search(tail)
        if other_m:
            # Cut if it sits after an existing non-empty segment
            if other_m.start() > 0:
                cut_pos = min(cut_pos, target.end + other_m.start())
                tail = text[target.end:cut_pos]

    val = tail.strip(" \t:;-–—|")
    return (val, target)
