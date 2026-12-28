"""Pair a column of field labels with a column of printed values on the same photo.

Stamped and tabular panels print labels in one column and values in another. A skewed stamp or
photo shifts every value by about the same vertical distance, so row-by-row pairing picks the
neighbouring row. Here one shared vertical shift is chosen for the whole table, and nothing is
returned unless at least two labels agree on it and no other shift explains as many.
"""
import re
from statistics import median
from typing import Dict, List, NamedTuple, Optional


class Cell(NamedTuple):
    field: str
    text: str
    index: int
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def middle(self) -> float:
        return (self.y1 + self.y2) / 2


_TAIL = r"(?:\s*\(\s*(?:incl[^)]*)?\)?)?[\s:./\-]*"
_LABELS = {
    "MANUFACTURING_DATE": r"(?:mfg|mfd|manufacturing|pkd|packed|packing|packaging)\.?\s*(?:date|dt|on)?"
                          r"|date\s+of\s+(?:mfg|manufacture|manufacturing|packing|packaging)",
    "EXPIRY_DATE": r"use\s*by|use\s*before|exp(?:iry)?\.?\s*(?:date|dt)?|date\s+of\s+expiry",
    "MRP": r"m\.?\s*r\.?\s*p\.?(?:\s*(?:rs\.?|₹))?",
    "NET_QUANTITY": r"net\s*(?:qty|quantity|wt|weight|content|vol|volume)\.?",
}
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
_VALUES = {
    "date": re.compile(
        # Two-part dates need "/" or "-", or a four-digit year, so that "2.06" stays a number.
        rf"(?:0?[1-9]|[12]\d|3[01])\s*[/.\-]\s*(?:0?[1-9]|1[0-2])\s*[/.\-]\s*(?:20)?\d\d"
        rf"|(?:0?[1-9]|1[0-2])\s*(?:[/\-]\s*(?:20)?\d\d|\.\s*20\d\d)"
        rf"|(?:(?:0?[1-9]|[12]\d|3[01])[\s./\-]*)?{_MONTH}[\s./'\-]*(?:20)?\d\d", re.IGNORECASE),
    "price": re.compile(r"(?:(?:rs\.?|₹|inr)\s*)?\d{1,6}\.\d{2}(?:\s*/-)?|(?:rs\.?|₹)\s*\d{1,6}(?:\s*/-)?"
                        r"|\d{1,6}\s*/-", re.IGNORECASE),
    "quantity": re.compile(r"\d{1,5}(?:\.\d+)?\s*(?:kg|g|gm|ml|l|litres?|n|u|units?|pcs?|capsules?|tablets?)",
                           re.IGNORECASE),
}
_KIND = {"MANUFACTURING_DATE": "date", "EXPIRY_DATE": "date", "MRP": "price", "NET_QUANTITY": "quantity"}


def _order(date_text: str) -> Optional[tuple]:
    """(year, month) of a numeric date, used only to reject a table that expires before it starts."""
    parts = re.findall(r"\d+", date_text)
    if len(parts) < 2 or re.search("[a-z]", date_text, re.IGNORECASE):
        return None
    return int(parts[-1]) % 100, int(parts[-2])


def _cells(blocks):
    labels, values = [], []
    for index, block in enumerate(blocks):
        text, box = str(block.get("text") or "").strip(), block.get("bbox")
        if not text or not box or len(box) != 4:
            continue
        for field, pattern in _LABELS.items():
            if re.fullmatch(rf"(?:{pattern}){_TAIL}", text, re.IGNORECASE):
                labels.append(Cell(field, text, index, *box))
        for kind, pattern in _VALUES.items():
            # A recovery pass can read the same printed value twice; one print is one value.
            if pattern.fullmatch(text) and not any(
                    seen.text == text and seen.x1 < box[2] and box[0] < seen.x2 and seen.y1 < box[3]
                    and box[1] < seen.y2 for seen in values):
                values.append(Cell(kind, text, index, *box))
    return labels, values


def holds_amount(blocks: List[dict], amount) -> bool:
    """Whether one of the photo's price cells prints this amount."""
    return any(value.field == "price" and float(re.search(r"\d+(?:\.\d+)?", value.text).group()) == float(amount)
               for value in _cells(blocks)[1])


def _assign(labels: List[Cell], values: List[Cell], shift: float, height: float):
    pairs = sorted(
        (abs(value.middle - label.middle - shift), label.index, value.index, label, value)
        for label in labels for value in values
        if value.field == _KIND[label.field] and value.x1 >= label.x2 - height
        and abs(value.middle - label.middle - shift) <= 0.6 * height)
    chosen: Dict[str, tuple] = {}
    used = set()
    for _, _, _, label, value in pairs:
        if label.field not in chosen and value.index not in used:
            chosen[label.field] = (label, value)
            used.add(value.index)
    for side in (0, 1):  # labels share a left edge, and so do values
        columns = [{f: pair for f, pair in chosen.items() if 0 <= pair[side].x1 - first[side].x1 <= 1.5 * height}
                   for first in chosen.values()]
        chosen = max(columns, key=len, default={})
    return chosen


def read_table(blocks: List[dict]) -> Dict[str, tuple]:
    """Return {field: (label Cell, value Cell)} for one photo's OCR blocks, or {} when unsure."""
    labels, values = _cells(blocks)
    if len({label.field for label in labels}) < 2 or len(values) < 2:
        return {}
    height = median(label.y2 - label.y1 for label in labels)
    found = []
    for label in labels:
        for value in values:
            shift = value.middle - label.middle
            if value.field == _KIND[label.field] and abs(shift) <= 3 * height:
                chosen = _assign(labels, values, shift, height)
                if len(chosen) >= 2:
                    found.append(chosen)
    if not found:
        return {}
    size = max(len(chosen) for chosen in found)
    best = {tuple(sorted((field, pair[1].text) for field, pair in chosen.items())): chosen
            for chosen in found if len(chosen) == size}
    if len(best) != 1:
        return {}
    chosen = next(iter(best.values()))
    if {"MANUFACTURING_DATE", "EXPIRY_DATE"} <= chosen.keys():
        made, ends = (_order(chosen[f][1].text) for f in ("MANUFACTURING_DATE", "EXPIRY_DATE"))
        if made and ends and ends < made:
            return {}
    return chosen
