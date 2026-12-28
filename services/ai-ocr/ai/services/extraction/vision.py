"""Optional local vision model. The model proposes; the OCR text of the same photo decides.

A proposal is used only when its words or digits are found on that photo, and even then the field
is left for the officer to confirm. A proposal the OCR text does not hold is kept apart as a
suggestion, never as a value. Any failure leaves the OCR result exactly as it was.
"""
import asyncio
import json
import re
import time
from statistics import median
from typing import Dict, List, Optional, Tuple

from core.config import settings
from core.logging import log_event
from schemas.base import Declaration
from services.extraction.parsers.mrp_parser import parse_mrp_detailed
from services.extraction.parsers.product_name_parser import has_product_noun
from services.extraction.parsers.quantity_parser import parse_quantity_detailed

_KEYS = {"PRODUCT_NAME": "product_name", "MANUFACTURER": "manufacturer", "MANUFACTURING_DATE": "mfg_date",
         "EXPIRY_DATE": "expiry_date", "MRP": "mrp", "NET_QUANTITY": "net_quantity"}
# A model date is never taken as a value: it could swap manufacture and expiry, or pass a weak stamp.
_SUGGEST_ONLY = ("MANUFACTURING_DATE", "EXPIRY_DATE")
_TOKEN = re.compile(r"[a-z]+|\d+")
_AMOUNT = re.compile(r"(?<!\d)(?<!\d\.)\d{1,6}(?:\.\d{1,2})?(?!\d|\.\d)")
_QUANTITY = re.compile(
    r"(?<!\d)(?<!\d\.)(\d+(?:\.\d+)?)\s*(kg|gm?s?|ml|l|litres?|n|u|units?|pcs?|pieces?|capsules?|caps?|tablets?)"
    r"(?![a-z])", re.IGNORECASE)
_PIN = re.compile(r"(?<!\d)\d{3}\s?\d{3}(?!\d)")
_COMPANY_END = re.compile(
    r"^(.*?\b(?:pvt\.?\s*ltd|private\s+limited|limited|ltd|llp)\b\.?)"
    r"[\s,;]+(.+)$", re.IGNORECASE)

_FOR_ANOTHER = re.compile(r"\b(?:manufactured|mfd|mfg)\.?\s*(?:&\s*packed\s*)?for\b", re.IGNORECASE)
_MAKER = re.compile(
    r"\bmanufactur(?:ed|er)\b(?:\s+[\w&]+){0,3}?\s+by\b|\bmanufactur(?:ed\s+by|er)\s*:"
    r"|\b(?:mfd|mfg|mfgd)\.?\s*(?:(?:&|and)\s*\w+\.?\s*)?by\b|\b(?:manufactured|packed)\s*(?:&|and)\s*\w+\s+by\b"
    r"|\bpacked\s+by\b", re.IGNORECASE)
_OTHER_PARTY = re.compile(r"\bmarket(?:ed|er)\b|\bmktd\b|\bimport(?:ed\s+by|er)\b|\bdistributed\s+by\b",
                          re.IGNORECASE)


def _tokens(text) -> List[str]:
    return _TOKEN.findall(str(text).casefold())


def _near(a, b, reach: float) -> bool:
    return max(a[0], b[0]) - min(a[2], b[2]) <= reach and max(a[1], b[1]) - min(a[3], b[3]) <= reach


def _covered(want: List[str], have: List[str]) -> set:
    """Positions of the wanted words that these OCR words account for. Numbers must match whole."""
    found = {i for i, word in enumerate(want) if word in have}
    for word in have:  # OCR often runs words together: "BASMATIRICE"
        if not word.isalpha():
            continue
        for start in range(len(want)):
            joined, end = "", start
            while end < len(want) and want[end].isalpha() and word.startswith(joined + want[end]):
                joined += want[end]
                end += 1
            if end - start > 1 and joined == word:
                found.update(range(start, end))
    return found


def _ground_words(value: str, blocks: List[dict]) -> Optional[List[dict]]:
    """Blocks lying together on one photo that hold every word of the value, else None."""
    want = _tokens(value)
    boxed = [b for b in blocks if b.get("bbox") and len(b["bbox"]) == 4 and _tokens(b.get("text", ""))]
    if not want or not boxed:
        return None
    reach = 2.5 * median(b["bbox"][3] - b["bbox"][1] for b in boxed)
    best = None
    for anchor in boxed:
        chosen, found = [anchor], _covered(want, _tokens(anchor["text"]))
        grew = bool(found)
        while grew and len(found) < len(want):
            grew = False
            for block in boxed:
                new = _covered(want, _tokens(block["text"])) - found
                if new and any(_near(block["bbox"], other["bbox"], reach) for other in chosen):
                    chosen.append(block)
                    found |= new
                    grew = True
        if len(found) == len(want) and (best is None or len(chosen) < len(best)):
            best = chosen
    return best


def _single(needle: str, blocks: List[dict]) -> Optional[List[dict]]:
    """One block that prints this figure, ignoring spaces, without cutting a number in two."""
    needle = re.sub(r"\s+", "", needle.casefold())
    head = r"(?<!\d)(?<!\d\.)" if needle[0].isdigit() else ""
    tail = r"(?!\.?\d)" if needle[-1].isdigit() else ""
    pattern = re.compile(head + re.escape(needle) + tail)
    return next(([b] for b in blocks
                 if b.get("bbox") and pattern.search(re.sub(r"\s+", "", str(b.get("text", "")).casefold()))), None)


def _under_maker_heading(support: List[dict], blocks: List[dict]) -> bool:
    """The nearest party heading at or above these words names a maker or packer."""
    top = min(b["bbox"][1] for b in support)
    left = min(b["bbox"][0] for b in support)
    height = median(b["bbox"][3] - b["bbox"][1] for b in support)
    headings = []
    for block in blocks:
        box, text = block.get("bbox"), str(block.get("text", ""))
        if not box or box[1] > top + height:
            continue
        if _FOR_ANOTHER.search(text):
            maker = False
        elif _MAKER.search(text):
            maker = True
        elif _OTHER_PARTY.search(text):
            maker = False
        else:
            continue
        headings.append((abs(top - box[1]) + abs(left - box[0]) / 4, maker))
    return bool(headings) and min(headings)[1]


def ground(field: str, value: str, blocks: List[dict]) -> Optional[Tuple[str, List[dict]]]:
    """(text to report, supporting blocks) when the photo's OCR holds the proposal, else None."""
    value = " ".join(str(value or "").split())
    if not value:
        return None
    if field in ("PRODUCT_NAME", "MANUFACTURER"):
        support = _ground_words(value, blocks)
        if not support or (field == "MANUFACTURER" and not _under_maker_heading(support, blocks)):
            return None
        return value, support
    if field == "MRP":
        found = _AMOUNT.search(value.replace(",", ""))
        text = found.group() if found else None
    else:
        found = _QUANTITY.search(value.replace(",", ""))
        text = f"{found[1]} {found[2]}" if found else None
    support = _single(text, blocks) if text else None
    return (text, support) if support else None


def _union(blocks: List[dict]) -> List[float]:
    return [min(b["bbox"][0] for b in blocks), min(b["bbox"][1] for b in blocks),
            max(b["bbox"][2] for b in blocks), max(b["bbox"][3] for b in blocks)]


def _declaration(field: str, text: str, support: List[dict], image_id: str) -> Optional[Declaration]:
    values = {"raw_value": text, "normalized_value": text}
    if field == "MRP":
        parsed = parse_mrp_detailed(f"MRP ₹ {text}", f"mrp rs {text}")
        if parsed.get("normalized_value") is None:
            return None
        values = {"raw_value": text, "normalized_value": parsed["normalized_value"], "normalized_unit": "INR"}
    elif field == "NET_QUANTITY":
        parsed = parse_quantity_detailed(f"Net Quantity: {text}", f"net quantity {text.casefold()}")
        if parsed.get("normalized_value") is None:
            return None
        values = {"raw_value": text, "normalized_value": parsed["normalized_value"],
                  "normalized_unit": parsed.get("normalized_unit")}
    elif field == "MANUFACTURER" and (split := _COMPANY_END.match(text) or re.match(r"^([^,]+),\s*(.+)$", text)):
        values = {"raw_value": split[1], "normalized_value": split[1], "address": split[2]}
    box = _union(support)
    return Declaration(
        field_name=field, confidence=min(float(b.get("confidence", 0.0)) for b in support),
        source_image_id=image_id, bounding_box=box, value_bounding_box=box,
        source_text=" ".join(str(b["text"]) for b in support), extraction_status="FOUND",
        review_status="NEEDS_REVIEW", selection_reason="vision_model_proposal_found_in_ocr", **values)


def _words(text) -> frozenset:
    return frozenset(re.findall(r"\w+", str(text).casefold()))


def apply_proposals(declarations: List[Declaration], blocks: List[dict],
                    answers: Dict[str, dict]) -> Tuple[List[Declaration], int]:
    """Merge {image id: model answer} into the extractor's declarations. Returns (declarations, accepted)."""
    grounded: Dict[str, list] = {}
    loose: Dict[str, List[str]] = {}
    for image_id, answer in answers.items():
        mine = [b for b in blocks if b.get("source_image_id") == image_id]
        for field, key in _KEYS.items():
            value = (answer or {}).get(key)
            if not isinstance(value, str) or not value.strip() or len(value) > 400:
                continue
            value = " ".join(value.split())
            if field in _SUGGEST_ONLY:
                loose.setdefault(field, []).append(value)
                continue
            hit = ground(field, value, mine)
            if hit:
                height = max(b["bbox"][3] - b["bbox"][1] for b in hit[1])
                grounded.setdefault(field, []).append((hit[0], hit[1], image_id, height))
            elif not _ground_words(value, mine):  # in the OCR text but refused is not "model only"
                loose.setdefault(field, []).append(value)

    results, accepted = [], 0
    for declaration in declarations:
        field = declaration.field_name
        current = str(declaration.raw_value or declaration.normalized_value or "")
        if current and declaration.address:
            current = f"{current}, {declaration.address}"
        found = grounded.get(field)
        if found:
            seen = [_words(item[0]) for item in found]
            if field == "PRODUCT_NAME":  # the name most photos agree on, then the one printed largest
                best = max(range(len(found)), key=lambda i: (seen.count(seen[i]), found[i][3]))
                # The extractor's title stays when it already names the commodity.
                wanted = not has_product_noun(current)
            else:  # the fullest reading
                best = max(range(len(found)), key=lambda i: (len(seen[i]), seen.count(seen[i])))
                wanted = not current or (field == "MANUFACTURER" and bool(_PIN.search(found[best][0]))
                                         and not _PIN.search(current))
            text, support, image_id, _ = found[best]
            replacement = _declaration(field, text, support, image_id) if wanted else None
            if replacement:
                results.append(replacement)
                accepted += 1
                continue
        suggestions = loose.get(field)
        if suggestions:
            best = max(suggestions, key=suggestions.count)
            # A date that only repeats the detected one with its label adds nothing.
            repeats = field in _SUGGEST_ONLY and _words(current) and _words(current) <= _words(best)
            if _words(best) != _words(current) and not repeats:
                declaration = declaration.model_copy(update={"suggested_value": best})
        results.append(declaration)
    return results, accepted


_ONE_AT_A_TIME = asyncio.Lock()


async def _ask(images: List[str], timeout: float) -> dict:
    process = await asyncio.create_subprocess_exec(
        settings.VLM_PYTHON, settings.VLM_WORKER, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        request = json.dumps({"model": settings.VLM_MODEL_DIR, "images": images}).encode()
        output, _ = await asyncio.wait_for(process.communicate(request), timeout)
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    if process.returncode != 0:
        raise RuntimeError(f"vision worker exited {process.returncode}")
    return json.loads(output.decode().strip().splitlines()[-1])


async def read_with_vision(declarations: List[Declaration], blocks: List[dict], images: Dict[str, str],
                           deadline: float) -> Tuple[List[Declaration], Optional[dict]]:
    """Run the model on {image id: photo path}. Off without VLM_MODEL_DIR; never loses the OCR result."""
    if not settings.VLM_MODEL_DIR or not images:
        return declarations, None
    began = time.monotonic()
    try:
        async with _ONE_AT_A_TIME:
            timeout = min(settings.VLM_TIMEOUT_S, deadline - time.monotonic())
            if timeout <= 0:
                raise TimeoutError
            reply = await _ask(list(images.values()), timeout)
        answers = dict(zip(images, reply["answers"], strict=True))
        merged, accepted = apply_proposals(declarations, blocks, answers)
        report = {"status": "ran", "accepted": accepted, "peak_memory_gb": reply.get("peak_memory_gb")}
    except TimeoutError:
        merged, report = declarations, {"status": "timeout"}
    except Exception as error:  # the model is optional: whatever it does, keep the OCR result
        merged, report = declarations, {"status": "failed", "error": type(error).__name__}
    report["seconds"] = round(time.monotonic() - began, 1)
    log_event("vision_model", **report)
    return merged, report
