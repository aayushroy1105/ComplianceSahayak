import re
from typing import Any, Dict, List, Optional, Tuple

from services.extraction.lexicon import (
    OTHER_SECTION_PATTERNS,
    get_field_label_matches,
    match_field_labels,
)

import unicodedata

_COUNTRY_CANONICAL: Dict[str, str] = {
    "india": "India",
    "bharat": "India",
    "china": "China",
    "p r c": "China",
    "pr c": "China",
    "p.r.c": "China",
    "p.r.c.": "China",
    "prc": "China",
    "peoples republic of china": "China",
    "people s republic of china": "China",
    "usa": "USA",
    "u s a": "USA",
    "united states": "USA",
    "united states of america": "USA",
    "uk": "UK",
    "u k": "UK",
    "united kingdom": "UK",
    "great britain": "UK",
    "germany": "Germany",
    "japan": "Japan",
    "south korea": "South Korea",
    "republic of korea": "South Korea",
    "korea": "South Korea",
    "vietnam": "Vietnam",
    "thailand": "Thailand",
    "indonesia": "Indonesia",
    "malaysia": "Malaysia",
    "singapore": "Singapore",
    "taiwan": "Taiwan",
    "france": "France",
    "italy": "Italy",
    "spain": "Spain",
    "espana": "Spain",
    "switzerland": "Switzerland",
    "netherlands": "Netherlands",
    "canada": "Canada",
    "australia": "Australia",
    "uae": "UAE",
    "united arab emirates": "UAE",
    "sri lanka": "Sri Lanka",
    "bangladesh": "Bangladesh",
    "nepal": "Nepal",
    "turkey": "Turkey",
    "turkiye": "Turkey",
    "poland": "Poland",
    "belgium": "Belgium",
    "austria": "Austria",
    "sweden": "Sweden",
    "denmark": "Denmark",
    "norway": "Norway",
    "finland": "Finland",
    "portugal": "Portugal",
    "ireland": "Ireland",
    "greece": "Greece",
    "czech republic": "Czech Republic",
    "hungary": "Hungary",
    "romania": "Romania",
    "brazil": "Brazil",
    "mexico": "Mexico",
    "argentina": "Argentina",
    "chile": "Chile",
    "colombia": "Colombia",
    "peru": "Peru",
    "egypt": "Egypt",
    "morocco": "Morocco",
    "south africa": "South Africa",
    "saudi arabia": "Saudi Arabia",
    "qatar": "Qatar",
    "oman": "Oman",
    "kuwait": "Kuwait",
    "bahrain": "Bahrain",
    "jordan": "Jordan",
    "israel": "Israel",
    "pakistan": "Pakistan",
    "philippines": "Philippines",
    "hong kong": "Hong Kong",
    "new zealand": "New Zealand",
}

_NON_COUNTRY_WORDS = {
    "see", "refer", "pack", "package", "label", "panel", "bottom", "top", "side",
    "above", "below", "origin", "country", "imported", "manufactured", "packed",
}

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_GLUED_EMAIL_PREFIX_RE = re.compile(r"^(?:e-?ma[il]{1,2}(?:address|id)?)(?=[A-Za-z0-9._%+-]{3,}@)", re.IGNORECASE)
_PHONE_RE = re.compile(
    r"(?:\b(?:0800|0808|1800|1860|866|877|888)(?:[ \t.-]+\d{2,4}){2,4}\b"
    r"|\b(?:0?800|1800|1860|0808)\d{6,8}\b"
    r"|(?:\+?\d{1,3}[ \t.-]?)?(?:\(?\d{2,5}\)?[ \t.-]?)?\d{3,5}[ \t.-]?\d{3,5}(?:[ \t.-]?\d{2,5})?)"
)
_VANITY_PHONE_RE = re.compile(
    r"(?<![A-Za-z0-9-])"
    r"(?:\+\d{1,3}[ \t.-])?"
    r"(?:1[ \t-]?8(?:00|88|77|66|55|44|33)|8\d{3}|1800|1860|0800|0808|1300|800)"
    r"(?:"
    r"(?:-[A-Za-z0-9]{1,}){1,4}"
    r"|(?:[ \t.]\d{3}[ \t.-][A-Za-z]{2,8}(?:[ \t.-][A-Za-z0-9]{2,6})?)"
    r"|(?:[ \t]+[A-Za-z]{4,10})"
    r")"
    r"(?![A-Za-z0-9-])",
    re.IGNORECASE,
)
_NON_PHONE_ID_MASK_RE = re.compile(
    r"(?:\b(?:batch|lot|fssai|regn\.?\s*n[o0]|cosmrec|eda\s+nn|lic\.?\s*n[o0]|pin)\b[^;\r\n,]{0,28}|(?<!\+)\b\d{12,14}\b)",
    re.IGNORECASE,
)
_VALID_TLD_RE = re.compile(
    r"\.(?:co\.in|co\.uk|com\.au|com\.my|com\.sg|co\.za|co\.nz|"
    r"com|in|org|net|edu|gov|io|co|biz|info|coop|global|example|"
    r"de|fr|ae|eu|ca|us|uk|au|nz|za|my|sg|jp|kr|cn|pl|es|it|nl|ch|se|no|fi|dk|be|at|ie|pt|lk)\b",
    re.IGNORECASE,
)
_KNOWN_EMAIL_TLDS = frozenset({
    "com", "org", "net", "edu", "gov", "info", "biz", "coop", "global", "io",
    "co", "example", "int", "mil", "name", "pro", "shop", "store", "care",
    "uk", "in", "de", "fr", "ae", "eu", "ca", "us", "au", "nz", "za", "my",
    "sg", "jp", "kr", "cn", "pl", "es", "it", "nl", "ch", "se", "no", "fi",
    "dk", "be", "at", "ie", "pt", "lk", "bd", "np", "pk", "br", "mx", "ar",
    "cl", "ru", "tr", "sa", "qa", "om", "kw", "bh", "jo", "il", "id", "th",
    "vn", "ph", "hk", "tw", "me", "cc", "tv",
})
_VALID_2PART_CCTLDS = frozenset({
    "co.in", "co.uk", "com.au", "com.my", "com.sg", "co.za", "co.nz",
    "co.jp", "co.kr", "com.br", "com.tr", "com.pk", "org.in", "net.in",
})
_EMAIL_SPACE_LOCAL_STOPWORDS = frozenset({
    "email", "e-mail", "mail", "write", "contact", "please", "reach", "queries",
    "feedback", "address", "details", "complaint", "complaints", "consumer",
    "customer", "phone", "call", "or", "at", "on", "to", "by", "and", "for", "from",
})
_EMAIL_COMMA_TLD_RE = re.compile(
    r"\b([A-Za-z0-9._%+-]+@[A-Za-z0-9-]+),([A-Za-z]{2,7}(?:\.[A-Za-z]{2,4})?)(?=$|[^A-Za-z0-9])",
)
_EMAIL_SPACE_TLD_RE = re.compile(
    r"\b([A-Za-z0-9._%+-]+@[A-Za-z0-9-]+)\s+(co\.in|co\.uk|com\.au|com|org|net|edu|gov|info|coop|global|example|in|de|fr|uk|us|ca|ae)(?=$|[\s/,;.)\]|])",
    re.IGNORECASE,
)
_EMAIL_SPACE_LOCAL_RE = re.compile(
    r"\b([A-Za-z0-9._-]{5,})[ \t]+([A-Za-z0-9._-]{1,4}@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b",
)
_ANY_AT_TOKEN_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+")
_NON_VANITY_PHONE_WORDS = {
    "street", "st", "road", "rd", "avenue", "ave", "lane", "ln", "blvd",
    "boulevard", "drive", "dr", "way", "marg", "chowk", "highway", "sector",
    "phase", "block", "plot", "floor", "tower", "building", "complex", "park",
    "plaza", "square", "circle", "suite", "apt", "area", "industrial", "nagar",
    "vihar", "colony", "india", "noida", "delhi", "mumbai", "jaipur",
    "bangalore", "bengaluru", "chennai", "kolkata", "pune", "hyderabad",
    "pvt", "ltd", "limited", "private", "llp", "llc", "inc", "corp", "co",
    "mg", "ml", "gm", "gms", "kg", "kgs", "ltr", "kcal", "grams", "litres",
    "liters", "units", "pcs", "nos", "pack", "packs", "months", "years",
    "days", "weeks",
}
_URL_RE = re.compile(
    r"(?:\b(?:https?://|www\.)[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?:/[^\s,;|)]*)?"
    r"|(?<![A-Za-z0-9.@])(?<!ww\.)\b[A-Za-z0-9-]{2,}(?:\.[A-Za-z0-9-]{2,})*\.(?:com|org|net|in|co\.in|co\.uk|ca|de|fr)/[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+)",
    re.IGNORECASE,
)
_POSTAL_ADDR_SIGNAL_RE = re.compile(
    r"(?:\b(?:p\.?\s*o\.?\s*box|road|rd\.?|street|st\.?|avenue|ave\.?|lane|ln\.?|sector|plot|phase|floor|"
    r"tower|park|plaza|nagar|marg|industrial|estate|house|mumbai|delhi|noida|jaipur|bengaluru|bangalore|"
    r"chennai|kolkata|hyderabad|pune|gurugram|haridwar|dubai|india|u\.?a\.?e\.?|greenford|cork|london|"
    r"almhult|sweden|germany|france)\b|\b\d{5,6}\b|\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b)",
    re.IGNORECASE,
)


def is_valid_email(email: str) -> bool:
    """Validate syntactic structure and genuine TLD/ccTLD (rejecting clipped strings like @lorealo)."""
    em = (email or "").strip().rstrip(".,;:)]|")
    if "@" not in em:
        return False
    local, _, domain = em.partition("@")
    if not local or not domain or "." not in domain:
        return False
    labels = [lb for lb in domain.split(".") if lb]
    if len(labels) < 2 or any(not re.fullmatch(r"[A-Za-z0-9-]+", lb) for lb in labels):
        return False
    last = labels[-1].lower()
    last_two = ".".join(labels[-2:]).lower()
    if last_two in _VALID_2PART_CCTLDS or last in _KNOWN_EMAIL_TLDS:
        return True
    return len(last) == 2 and last.isalpha()


def repair_email_glitches(text: str, *, allow_space_local: bool = False) -> str:
    """Repair common OCR punctuation splits in email addresses within contact text."""
    out = text or ""

    def _fix_comma(m: re.Match) -> str:
        cand = f"{m.group(1)}.{m.group(2)}"
        return cand if is_valid_email(cand) else m.group(0)

    out = _EMAIL_COMMA_TLD_RE.sub(_fix_comma, out)

    def _fix_space_tld(m: re.Match) -> str:
        cand = f"{m.group(1)}.{m.group(2)}"
        return cand if is_valid_email(cand) else m.group(0)

    out = _EMAIL_SPACE_TLD_RE.sub(_fix_space_tld, out)

    if allow_space_local:
        def _fix_space_local(m: re.Match) -> str:
            w1, rest = m.group(1), m.group(2)
            if (
                w1.lower() in _EMAIL_SPACE_LOCAL_STOPWORDS
                or "/" in w1
                or ":" in w1
                or w1.count("-") > 1
                or len(re.findall(r"\d", w1)) >= 4
                or len(re.findall(r"[A-Za-z]", w1)) < 4
                or not is_valid_email(f"{w1}_{rest}")
            ):
                return m.group(0)
            return f"{w1}_{rest}"

        out = _EMAIL_SPACE_LOCAL_RE.sub(_fix_space_local, out)

    return out


def _is_valid_vanity_phone(cand: str, full_text: str, end_pos: int) -> bool:
    """Validate toll-free vanity/alphanumeric telephone numbers while rejecting street addresses."""
    alnum = re.sub(r"[^A-Za-z0-9]", "", cand)
    alpha = re.findall(r"[A-Za-z]", cand)
    if not (7 <= len(alnum) <= 15) or len(alpha) < 2:
        return False

    alpha_words = re.findall(r"[A-Za-z]+", cand)
    if not any(len(w) >= 2 for w in alpha_words):
        return False
    if any(w.lower() in _NON_VANITY_PHONE_WORDS for w in alpha_words):
        return False

    has_hyphen = "-" in cand
    has_exchange = bool(re.search(r"[ \t.]\d{3}[ \t.-][A-Za-z]", cand))
    if not has_hyphen and not has_exchange:
        # Unhyphenated "1800 WORD" must be uppercase vanity code and not precede street/address nouns
        if not all(w.isupper() for w in alpha_words):
            return False
        nxt = re.match(r"^[ \t]*([A-Za-z]+)", full_text[end_pos:])
        if nxt and nxt.group(1).lower() in _NON_VANITY_PHONE_WORDS:
            return False

    return True


def _clean_email_token(raw_email: str) -> str:
    cleaned = _GLUED_EMAIL_PREFIX_RE.sub("", raw_email.strip()).lstrip(":-_.")
    cleaned = cleaned.rstrip(".,;:)]|")
    return cleaned if "@" in cleaned else raw_email


def extract_contacts_from_text(text: str, *, allow_space_local: bool = False) -> Dict[str, List[str]]:
    """Extract emails, valid phone numbers (numeric and toll-free vanity), and URLs from text."""
    norm_in = (text or "").replace("\uff1a", ":").replace("：", ":")
    # Repair leading OCR L/I->1 on separated toll-free prefixes (e.g. "L800 209 2151" -> "1800 209 2151")
    norm_in = re.sub(r"\b[LlIi](?=800[ \t.-]+\d{3,4}[ \t.-]+\d{3,4}\b)", "1", norm_in)
    norm_in = repair_email_glitches(norm_in, allow_space_local=allow_space_local)
    raw_emails = _EMAIL_RE.findall(norm_in)
    emails = [
        em for em in dict.fromkeys(_clean_email_token(raw) for raw in raw_emails)
        if is_valid_email(em)
    ]

    # Mask valid and malformed @email tokens so clipped local/domain fragments do not become URLs/phones
    email_masked = _EMAIL_RE.sub(" ", norm_in)
    email_masked = _ANY_AT_TOKEN_RE.sub(" ", email_masked)
    urls = list(dict.fromkeys(u.rstrip(".,;:)") for u in _URL_RE.findall(email_masked)))

    # Avoid extracting digits/phones embedded inside emails, URLs, Batch/Lot/Regn codes, or EAN-13 barcodes
    scrubbed = _URL_RE.sub(" ", email_masked)
    scrubbed = _NON_PHONE_ID_MASK_RE.sub(" ", scrubbed)
    matched_phones: List[Tuple[int, str]] = []

    vanity_chars = list(scrubbed)
    for m in _VANITY_PHONE_RE.finditer(scrubbed):
        cand = m.group(0).strip(" .,-():|/")
        if _is_valid_vanity_phone(cand, scrubbed, m.end()):
            matched_phones.append((m.start(), cand))
            for k in range(m.start(), m.end()):
                vanity_chars[k] = " "
    scrubbed_num = "".join(vanity_chars)

    for m in _PHONE_RE.finditer(scrubbed_num):
        cand = m.group(0).strip(" .,-:|/")
        if not cand.startswith("("):
            cand = cand.lstrip(")")
        if "(" not in cand:
            cand = cand.rstrip(")")
        cand = cand.strip(" .,-:|/")
        digits = re.sub(r"\D", "", cand)
        # PIN codes are 6 digits; real helplines/toll-free/landlines have >= 8 digits
        if 8 <= len(digits) <= 14:
            # Standard 1800/1-800/1860/0800/0808 toll-free numbers require >=10 digits; Indian 1800 requires >=11 digits or >=3-digit final group (rejecting '1800 1800 80', '1-800-4254')
            is_tf_digits = digits.startswith(("1800", "1860", "0800", "0808"))
            if is_tf_digits:
                if len(digits) < 10:
                    continue
                tf_groups = re.findall(r"\d+", cand)
                if digits.startswith(("1800", "1860")) and len(tf_groups) >= 3 and len(tf_groups[-1]) <= 2:
                    continue
            # Exclude 10+ digit barcodes/serials with zero formatting unless toll-free/country prefixed
            if len(digits) > 11 and not cand.startswith("+") and " " not in cand and "-" not in cand:
                continue
            # Reject unformatted bare 8-digit integers unless toll-free/country-coded or preceded by phone keyword
            is_unformatted = (
                "+" not in cand
                and " " not in cand
                and "-" not in cand
                and "(" not in cand
                and not cand.startswith(("1800", "1860", "0800", "0808", "800"))
            )
            if is_unformatted and len(digits) <= 10:
                before = scrubbed_num[max(0, m.start() - 28):m.start()]
                if not re.search(r"\b(?:tel\.?|phone|ph\.?|call|helpline|hotline|fax|toll|mob(?:ile)?)\s*[:.\-]?\s*$", before, re.IGNORECASE):
                    continue
            matched_phones.append((m.start(), cand))

    matched_phones.sort(key=lambda item: item[0])
    phones = list(dict.fromkeys(cand for _, cand in matched_phones))
    return {"emails": emails, "phones": phones, "urls": urls}


def _parse_country_of_origin(text: str) -> Dict[str, Any]:
    origin_labels = get_field_label_matches(text, "COUNTRY_OF_ORIGIN")
    if not origin_labels:
        return {
            "status": "MISSING",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": "none",
            "completeness": 0.0,
            "reason": "no_origin_label",
        }

    # Skip chained origin phrases such as "Country of Origin. Made in China"
    anchor = origin_labels[0]
    for nxt in origin_labels[1:]:
        between = text[anchor.end:nxt.start].strip(" \t.:;-–—/")
        if not between:
            anchor = nxt
        else:
            break

    all_labels = match_field_labels(text)
    cut_pos = len(text)
    for m in all_labels:
        if m.start > anchor.end and m.field != "COUNTRY_OF_ORIGIN":
            cut_pos = min(cut_pos, m.start)
    tail = text[anchor.end:cut_pos].lstrip(" \t.:;-–—/")

    # Cut at clause delimiter, slash translation, hyphen-chained translation, trailing agency ("by ..." / "par ..."), "for:" target, or sentence period
    seg = re.split(
        r"[\r\n;,()|/]+|(?<=[A-Za-z]{2})\s*[-–]\s*(?=(?:fabriqu|fabricad|prodott|hergestellt|wyprodukow|vyroben|proizved|izgatavot|pagamint|gemaakt|[A-Z][a-z]{2,}\s+[a-z]{2}))"
        r"|(?<=[A-Za-z]{2})\.(?:\s+|$)|\s+\b(?:by|par|von|distributed\s+by|marketed\s+by|for\s+more)\b|\s+\bfor\b(?=\s*[:/]|\s*$)",
        tail,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0].strip()
    clean_words_str = re.sub(r"[^A-Za-z\s]", " ", seg)
    clean_words_str = re.sub(r"\s+", " ", clean_words_str).strip()
    if not clean_words_str:
        return {
            "status": "UNCERTAIN",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": anchor.tier,
            "completeness": 0.0,
            "reason": f"origin_label_empty_value({anchor.alias})",
        }

    # Trim noisy trailing filler words if any
    words = [w for w in clean_words_str.split() if len(w) >= 1]
    if not words or words[0].lower() in _NON_COUNTRY_WORDS or len(words) > 5:
        return {
            "status": "UNCERTAIN",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": anchor.tier,
            "completeness": 0.0,
            "reason": f"non_country_phrase({anchor.alias})",
        }

    clean_folded = "".join(c for c in unicodedata.normalize("NFKD", clean_words_str) if not unicodedata.combining(c))
    key = clean_folded.lower()
    if key.startswith("the "):
        key = key[4:].strip()
    canonical = _COUNTRY_CANONICAL.get(key)
    if canonical is None:
        # Handle spaced acronyms like "P R C" or "U S A"
        compact = key.replace(" ", "")
        canonical = _COUNTRY_CANONICAL.get(compact)
    if canonical is None:
        # Handle trailing single-word OCR glyph right after country name (e.g. "UAE ulyle")
        k_parts = key.split()
        if len(k_parts) >= 2:
            for k_end in range(min(3, len(k_parts) - 1), 0, -1):
                pref = " ".join(k_parts[:k_end])
                if pref in _COUNTRY_CANONICAL:
                    canonical = _COUNTRY_CANONICAL[pref]
                    break
    if canonical is None:
        return {
            "status": "UNCERTAIN",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": anchor.tier,
            "completeness": 0.0,
            "reason": f"invalid_or_unknown_country({clean_words_str})",
        }

    comp = 1.8
    return {
        "status": "FOUND",
        "normalized_value": canonical,
        "normalized_unit": None,
        "raw_value": clean_words_str,
        "label_tier": anchor.tier,
        "completeness": comp,
        "reason": f"origin_label={anchor.alias}",
    }


_CONTACT_PERSON_LINE_RE = re.compile(
    r"^(?:(?:the\s+)?(?:manager|officer|executive|head|in-?charge|coordinator)\b.*|"
    r"(?:the\s+)?(?:consumer|customer)\s+(?:care|relations|service|grievance)\s+(?:manager|officer|executive|cell|desk)\b.*)$",
    re.IGNORECASE,
)
_PHONE_LINE_PREFIX_RE = re.compile(
    r"^(?:(?:or|and)\s+)?(?:phone(?:\s+no\.?)?|tel(?:\.?|ephone)?|ph\.?|call(?:\s+us(?:\s+at)?)?|toll[\s-]*free(?:\s+no\.?)?|mob(?:ile)?(?:\s+no\.?)?|helpline)\s*[:.\-]?\s*",
    re.IGNORECASE,
)
_EMAIL_LINE_PREFIX_RE = re.compile(
    r"^(?:(?:or|and)\s+)?(?:e-?mail(?:\s+us(?:\s+at)?|\s+id)?|mail)\s*[:.\-]?\s*",
    re.IGNORECASE,
)
_URL_LINE_PREFIX_RE = re.compile(
    r"^(?:(?:or|and)\s+)?(?:visit\s+us\s+at|website|web|url)\s*[:.\-]?\s*",
    re.IGNORECASE,
)
_CONTACT_ROLE_TAIL_RE = re.compile(r"^\s*(?:manager|officer|executive|execulive|head|cell|desk|line\s+inquiries)\b", re.IGNORECASE)
_DANGLING_CARE_NOISE_RE = re.compile(
    r"^(?:details?|execu[lt]ive|call|e-?mail|emai?l|emal?l\s*address|at\s+toll\s*free\s*(?:no\.?|number)|line\s+inquiries)\s*[:,.\-]*\s*",
    re.IGNORECASE,
)
_INLINE_CARE_CUT_RE = re.compile(
    r"(?:\b(?:h[iu]l\s+)?regn\.?\s*n[o0]\.?|\beda\s+nn\b|\bcosmrec[a-z0-9]*|\bminimum\s+thickness\b).*",
    re.IGNORECASE,
)
_ADDRESS_LINE_PREFIX_RE = re.compile(r"^(?:address|registered\s+address|office\s+address)\s*[:.\-]?\s*", re.IGNORECASE)
_ADDRESS_REF_RE = re.compile(
    r"\b(?:same\s+as\s+(?:manufacturing|manufacturer(?:'s)?|packer(?:'s)?|importer(?:'s)?|registered|above)\s*(?:address)?|"
    r"at\s+(?:the\s+)?(?:manufacturer(?:'s)?|above|registered)\s+address|"
    r"same\s+as\s+above)\b",
    re.IGNORECASE,
)


_CARE_WRAPPER_NOISE_RE = re.compile(
    r"\b(?:"
    r"contact\s+(?:with\s+)?(?:our\s+)?(?:customer|consumer)\s+care\s+ex\w*(?:\s+at\s+(?:the\s+)?(?:'?marketed\s+by'?\s*address|above\s+address))?"
    r"|suggestion\s*,?\s*p?lease\s+call"
    r"|address\s*[:.\-]?\s*\(?\s*same\s+as\s+(?:mentioned\s+)?above\s*\)?"
    r"|\(?same\s+as\s+above\)?"
    r"|\b\d{1,2}M\b"
    r")\b",
    re.IGNORECASE,
)


def _has_genuine_postal_address(addr: Optional[str]) -> bool:
    """Return True if *addr* is a real multi-word postal/corporate address (not a role stub or fragment)."""
    if not addr:
        return False
    s = re.sub(r"\s+", " ", addr).strip(" ,.;:-")
    if len(s) < 12:
        return False
    low = s.lower()
    if any(ref in low for ref in ("same as", "above address", "marketed by", "mentioned above", "at above", "refer below")):
        return False
    # Reject dangling email fragments / broken toll-free stubs
    if "@" in s or re.search(r"\b1800-\d+-[A-Za-z]\b", s):
        return False
    tokens = [t for t in re.findall(r"[A-Za-z0-9]+", s) if len(t) >= 2]
    if len(tokens) < 4:
        return False
    return bool(
        _POSTAL_ADDR_SIGNAL_RE.search(s)
        or re.search(r"\b(?:pvt\.?\s*ltd\.?|private\s+limited|ltd\.?|limited|l\.?l\.?c\.?|llc|ab|gmbh|inc\.?)\b", s, re.IGNORECASE)
    )


def format_canonical_consumer_care(structured: Dict[str, Any]) -> Optional[str]:
    """Build canonical CONSUMER_CARE normalized_value (phones + emails; URLs/address only when both absent)."""
    phones = list(dict.fromkeys(p.strip() for p in (structured.get("phones") or []) if p and p.strip()))
    emails = list(dict.fromkeys(e.strip() for e in (structured.get("emails") or []) if e and e.strip()))
    urls = list(dict.fromkeys(u.strip() for u in (structured.get("urls") or []) if u and u.strip()))
    addr = (structured.get("contact_address") or "").strip() or None

    if phones or emails:
        return ", ".join(phones + emails)
    if urls:
        parts = list(urls)
        if _has_genuine_postal_address(addr):
            parts.append(addr)  # type: ignore[arg-type]
        return ", ".join(parts)
    if _has_genuine_postal_address(addr):
        return addr
    return None


def parse_structured_consumer_care(
    body_text: str,
    resolved_entity_addresses: Optional[Dict[str, str]] = None,
    *,
    allow_space_local: bool = False,
) -> Dict[str, Any]:
    """Extract structured consumer-care fields without discarding the complete address."""
    contacts = extract_contacts_from_text(body_text or "", allow_space_local=allow_space_local)
    raw_lines = [ln.strip() for ln in re.split(r"[\r\n]+", body_text or "") if ln.strip()]

    contact_person: Optional[str] = None
    address_parts: List[str] = []
    address_reference: Optional[str] = None

    for ln in raw_lines:
        clean_ln = ln.strip(" \t,;")
        if not clean_ln:
            continue

        # Check explicit phone / email / url sub-lines
        if _PHONE_LINE_PREFIX_RE.match(clean_ln):
            rem = _PHONE_LINE_PREFIX_RE.sub("", clean_ln).strip(" ,;")
            for ph in contacts["phones"]:
                rem = rem.replace(ph, "")
            if len(re.findall(r"[A-Za-z]", rem)) < 3:
                continue
        if _EMAIL_LINE_PREFIX_RE.match(clean_ln):
            rem = _EMAIL_LINE_PREFIX_RE.sub("", clean_ln).strip(" ,;")
            for em in contacts["emails"]:
                rem = rem.replace(em, "")
            if len(re.findall(r"[A-Za-z]", rem)) < 3:
                continue
        if _URL_LINE_PREFIX_RE.match(clean_ln):
            rem = _URL_LINE_PREFIX_RE.sub("", clean_ln).strip(" ,;")
            for u in contacts["urls"]:
                rem = rem.replace(u, "")
            if len(re.findall(r"[A-Za-z]", rem)) < 3:
                continue

        # Standalone pure phone/email/url line
        stripped_contacts = clean_ln
        for tok in contacts["emails"] + contacts["urls"] + contacts["phones"]:
            stripped_contacts = stripped_contacts.replace(tok, "")
        if len(re.findall(r"[A-Za-z]", stripped_contacts)) < 2:
            continue

        # Explicit "Address:" prefix
        if _ADDRESS_LINE_PREFIX_RE.match(clean_ln):
            addr_body = _ADDRESS_LINE_PREFIX_RE.sub("", clean_ln).strip(" ,;")
            if _ADDRESS_REF_RE.search(addr_body):
                address_reference = addr_body
            elif addr_body:
                address_parts.append(addr_body)
            continue

        # Address reference without "Address:" prefix
        if _ADDRESS_REF_RE.search(clean_ln) and len(clean_ln) <= 60:
            address_reference = clean_ln
            continue

        # Contact person / role line (split trailing genuine postal address after ':' if combined on one line)
        if contact_person is None and not address_parts and _CONTACT_PERSON_LINE_RE.match(clean_ln):
            m_role_addr = re.match(r"^([^:,]{3,60}?)\s*:\s*(.+)$", clean_ln)
            if m_role_addr and _has_genuine_postal_address(m_role_addr.group(2)):
                contact_person = m_role_addr.group(1).strip()
                clean_ln = m_role_addr.group(2).strip()
            else:
                contact_person = clean_ln
                continue

        # Clean leading dangling sub-headers ("Details:", "Execulive.", "Call:,") inside address lines
        cleaned_addr = clean_ln
        if _DANGLING_CARE_NOISE_RE.match(cleaned_addr):
            cleaned_addr = _DANGLING_CARE_NOISE_RE.sub("", cleaned_addr).strip(" \t,;")
        cleaned_addr = _INLINE_CARE_CUT_RE.sub("", cleaned_addr).strip(" \t,;")
        if not cleaned_addr or len(re.findall(r"[A-Za-z0-9]", cleaned_addr)) < 3:
            continue
        address_parts.append(cleaned_addr)

    contact_address: Optional[str] = None
    if address_parts:
        contact_address = re.sub(r"\s*,\s*,+", ", ", ", ".join(p.rstrip(",") for p in address_parts))
        contact_address = re.sub(r"\s+", " ", contact_address).strip()

    # Resolve references such as "Same as Manufacturing Address" when the target address is known
    if address_reference and not contact_address and resolved_entity_addresses:
        ref_low = address_reference.lower()
        # An explicit packed-by reference cannot be resolved to another party.
        if "packer" not in ref_low:
            target_key = "IMPORTER" if "importer" in ref_low else "MANUFACTURER"
            contact_address = resolved_entity_addresses.get(target_key)

    return {
        "contact_person": contact_person,
        "contact_address": contact_address,
        "address_reference": address_reference,
        "phones": contacts["phones"],
        "emails": contacts["emails"],
        "urls": contacts["urls"],
    }


def _parse_consumer_care(
    text: str,
    resolved_entity_addresses: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    text = (text or "").replace("\uff1a", ":").replace("：", ":")
    care_labels = get_field_label_matches(text, "CONSUMER_CARE")
    if not care_labels:
        return {
            "status": "MISSING",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": "none",
            "completeness": 0.0,
            "reason": "no_consumer_care_label",
            "structured_value": None,
        }

    # Anchor on the FIRST Consumer Care label, NOT later embedded colons/Email
    anchor = care_labels[0]
    all_labels = match_field_labels(text)
    cut_pos = len(text)
    for m in all_labels:
        if m.start > anchor.end and m.field != "CONSUMER_CARE":
            cut_pos = min(cut_pos, m.start)

    tail = text[anchor.end:cut_pos]
    for tag, pat in OTHER_SECTION_PATTERNS:
        other_m = pat.search(tail)
        if other_m and other_m.start() > 0:
            if tag == "BATCH_LOT":
                # Only cut on actual batch/lot values containing digits, not instructions ("Indicating Batch No. and Manufacturing Date")
                if not re.search(r"\b(?:batch|lot)\s*(?:no\.?|code)?\s*[:.\-]?\s*[A-Z0-9\-]*\d", tail[other_m.start():other_m.start() + 30], re.IGNORECASE):
                    continue
            if tag in {
                "BATCH_LOT", "PRODUCT_MODEL", "PRODUCT_INFO", "UNIT_SALE_PRICE",
                "COLOUR", "CONTAINS", "SERIAL_SKU", "PLASTIC_WASTE",
                "NUTRITION", "INGREDIENTS", "WEBSITE_INFO", "REGN_EPR", "COSMREC", "RDA_NUTR", "LICENSE",
            }:
                cut_pos = min(cut_pos, anchor.end + other_m.start())
                tail = text[anchor.end:cut_pos]

    raw_after_anchor = text[anchor.end:cut_pos]
    if _CONTACT_ROLE_TAIL_RE.match(raw_after_anchor) and anchor.alias not in {"for consumer complaints contact", "feedback"}:
        body = text[anchor.start:cut_pos].strip(" \t:;-–—/\r\n")
    else:
        body = raw_after_anchor.strip(" \t:;-–—/\r\n")
        body = _DANGLING_CARE_NOISE_RE.sub("", body).strip(" \t:;-–—/\r\n")
    body = _INLINE_CARE_CUT_RE.sub("", body).strip(" \t:;-–—/\r\n,.")
    body = repair_email_glitches(body, allow_space_local=True)
    for raw_em in _EMAIL_RE.findall(body):
        clean_em = _clean_email_token(raw_em)
        if clean_em != raw_em:
            body = body.replace(raw_em, f"E-mail: {clean_em}")
    contacts = extract_contacts_from_text(body, allow_space_local=True) if body else {"emails": [], "phones": [], "urls": []}
    if not body or (
        len(re.findall(r"[A-Za-z]", body)) < 3
        and not contacts["phones"]
        and not contacts["emails"]
        and not contacts["urls"]
    ):
        return {
            "status": "UNCERTAIN",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": anchor.tier,
            "completeness": 0.0,
            "reason": f"empty_consumer_care_body({anchor.alias})",
            "structured_value": None,
        }

    # Preserve original case while normalizing multiline punctuation joins cleanly for raw_value
    raw_lines = [ln.strip() for ln in re.split(r"[\r\n]+", body) if ln.strip()]
    joined_parts: List[str] = []
    for ln in raw_lines:
        if not joined_parts:
            joined_parts.append(ln.rstrip(","))
        else:
            joined_parts.append(ln)
    raw_clean = ", ".join(p.strip().rstrip(",") if idx < len(joined_parts) - 1 else p.strip() for idx, p in enumerate(joined_parts))
    raw_clean = re.sub(r"\s*,\s*,+", ", ", raw_clean)
    raw_clean = re.sub(r"\s+", " ", raw_clean).strip()

    structured = parse_structured_consumer_care(
        body,
        resolved_entity_addresses=resolved_entity_addresses,
        allow_space_local=True,
    )
    contacts = {
        "emails": structured["emails"],
        "phones": structured["phones"],
        "urls": structured["urls"],
    }
    canonical_norm = format_canonical_consumer_care(structured)
    if not canonical_norm:
        return {
            "status": "UNCERTAIN",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": anchor.tier,
            "completeness": 0.0,
            "reason": f"incomplete_consumer_care_fragment({anchor.alias})",
            "structured_value": structured,
        }

    comp = 0.4
    if contacts["emails"]:
        comp += 0.55
        if any(_VALID_TLD_RE.search(em) for em in contacts["emails"]):
            comp += 0.12
    if contacts["phones"]:
        comp += 0.55
    if contacts["urls"]:
        comp += 0.20
    if len(raw_clean.split()) >= 4:
        comp += 0.25
    if structured["contact_address"] or structured["contact_person"]:
        comp += 0.10
    comp = min(2.0, comp)

    return {
        "status": "FOUND",
        "normalized_value": canonical_norm,
        "normalized_unit": None,
        "raw_value": raw_clean,
        "label_tier": anchor.tier,
        "completeness": comp,
        "reason": f"care_label={anchor.alias}(emails={len(contacts['emails'])},phones={len(contacts['phones'])},urls={len(contacts['urls'])})",
        "structured_value": structured,
    }


def parse_general_detailed(
    text: str,
    norm_text: str,
    field_name: str,
    resolved_entity_addresses: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Extract COUNTRY_OF_ORIGIN, CONSUMER_CARE, or PRODUCT_NAME (stub) with metadata."""
    if not text:
        return {
            "status": "MISSING",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": "none",
            "completeness": 0.0,
            "reason": "empty",
        }
    if field_name == "COUNTRY_OF_ORIGIN":
        return _parse_country_of_origin(text)
    if field_name == "CONSUMER_CARE":
        return _parse_consumer_care(text, resolved_entity_addresses=resolved_entity_addresses)
    return {
        "status": "MISSING",
        "normalized_value": None,
        "normalized_unit": None,
        "raw_value": None,
        "label_tier": "none",
        "completeness": 0.0,
        "reason": "unsupported_general_field",
    }


def parse_general(text: str, norm_text: str, field_name: str) -> Tuple[str, Any, Optional[str], Optional[str]]:
    """
    Extracts Country of Origin and Consumer Care.
    Returns: (status, normalized_value, normalized_unit, exact_raw_value)
    """
    res = parse_general_detailed(text, norm_text, field_name)
    return (
        res["status"],
        res["normalized_value"],
        res["normalized_unit"],
        res["raw_value"],
    )
