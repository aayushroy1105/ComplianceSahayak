"""Evidence-based candidate arbitration and traceability generation.

Replaces naive first-match-wins / naive conflict flagging with structured
scoring over completeness, label strength, semantic role, spatial proximity,
and OCR confidence, while recording why the winner was chosen and why
competing candidates were rejected.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from schemas.base import Declaration
from services.extraction.parsers.quantity_parser import quantity_for_comparison


_ROLE_WEIGHTS: Dict[str, float] = {
    "primary": 4.0,
    "visual_title": 3.5,
    "paired": 3.0,
    "fallback": 0.8,
    "subcomponent": -2.5,
    "address_incidental": -3.5,
    "nutrition": -4.0,
}

_TIER_WEIGHTS: Dict[str, float] = {
    "strong": 3.5,
    "medium": 2.0,
    "pair": 1.6,
    "none": 0.0,
}

_KIND_WEIGHTS: Dict[str, float] = {
    "paragraph": 0.45,
    "line": 0.30,
    "block": 0.20,
    "pair": 0.10,
    "fallback": 0.0,
}

_DEMOTED_ROLES: Set[str] = {"subcomponent", "address_incidental", "nutrition", "fallback"}


@dataclass
class Candidate:
    field_name: str
    raw_value: Optional[str]
    normalized_value: Any
    normalized_unit: Optional[str] = None
    confidence: float = 0.0
    source_image_id: str = "img1"
    bounding_box: Optional[List[float]] = None
    source_text: Optional[str] = None
    source_block_indices: List[int] = field(default_factory=list)
    label_tier: str = "none"          # strong | medium | pair | none
    semantic_role: str = "primary"    # primary | visual_title | paired | subcomponent | address_incidental | nutrition | fallback
    completeness_score: float = 0.0   # 0.0 .. 2.0
    spatial_distance: float = 0.0
    source_kind: str = "block"        # paragraph | line | block | pair | fallback
    is_vertical: bool = False
    extra_score: float = 0.0
    reason: str = ""
    status_hint: str = "FOUND"        # FOUND | UNCERTAIN
    structured_value: Optional[Dict[str, Any]] = None
    review_status: Optional[str] = None
    value_bounding_box: Optional[List[float]] = None


def _norm_tokens(val: Any) -> Set[str]:
    if val is None:
        return set()
    return set(re.findall(r"[a-z0-9]+", str(val).lower()))


def _canonical_key(field_name: str, val: Any, unit: Optional[str]) -> Tuple[Any, Optional[str]]:
    if isinstance(val, (int, float)):
        if field_name == "NET_QUANTITY" and unit:
            val, unit = quantity_for_comparison(val, unit)
        return (round(float(val), 4), (unit or "").lower() or None)
    s = re.sub(r"\s+", " ", str(val or "").strip().lower())
    s_clean = re.sub(r"[.,;:]+$", "", s)
    if field_name in {"MANUFACTURER", "IMPORTER", "COUNTRY_OF_ORIGIN", "PRODUCT_NAME"}:
        return (s_clean, None)
    return (s_clean, (unit or "").lower() or None)


def _values_compatible(field_name: str, a: Candidate, b: Candidate) -> bool:
    """Return True if *a* and *b* express the same underlying value or one refines the other."""
    ka = _canonical_key(field_name, a.normalized_value, a.normalized_unit)
    kb = _canonical_key(field_name, b.normalized_value, b.normalized_unit)
    if ka == kb:
        return True

    sa = str(ka[0] or "")
    sb = str(kb[0] or "")
    if not sa or not sb:
        return True

    if field_name in {"MANUFACTURING_DATE", "EXPIRY_DATE"}:
        # YYYY-MM vs YYYY-MM-DD of the same month/year refines precision rather than conflicting
        if sa.startswith(sb) or sb.startswith(sa):
            return True
        if field_name == "EXPIRY_DATE":
            ta = (a.structured_value or {}).get("date_type")
            tb = (b.structured_value or {}).get("date_type")
            if {ta, tb} == {"absolute_date", "relative_shelf_life"}:
                return True
        return False

    if field_name in {"MANUFACTURER", "IMPORTER", "CONSUMER_CARE", "PRODUCT_NAME"}:
        # Prefix or token-subset containment means one version is truncated vs full
        if sa in sb or sb in sa:
            return True
        ta = _norm_tokens(sa)
        tb = _norm_tokens(sb)
        if ta and tb and (ta.issubset(tb) or tb.issubset(ta)):
            return True

    return False


def _apply_product_name_subsumption_bonus(candidates: List[Candidate]) -> Dict[int, float]:
    """Boost specific titles ONLY when supported by an independent generic explicit label.

    Requires disjoint source_block_indices so a stacked candidate can never self-boost
    against its own constituent sub-line.
    """
    adjustments: Dict[int, float] = {i: 0.0 for i in range(len(candidates))}
    for i, c in enumerate(candidates):
        if not c.normalized_value or c.semantic_role not in {"visual_title", "primary"}:
            continue
        tc = _norm_tokens(c.normalized_value)
        if len(tc) < 2:
            continue
        c_blocks = set(c.source_block_indices or [])
        for j, other in enumerate(candidates):
            if i == j or not other.normalized_value:
                continue
            # Must be an independent explicit label (e.g. "Product Name: Earphones")
            if other.semantic_role != "primary" or other.label_tier not in {"strong", "medium"}:
                continue
            other_blocks = set(other.source_block_indices or [])
            if c_blocks and other_blocks and (c_blocks & other_blocks):
                continue
            to = _norm_tokens(other.normalized_value)
            if not to:
                continue
            if len(to) <= 4 and to < tc:
                adjustments[i] += 4.2
                break
            if len(tc) <= 3 and tc < to:
                adjustments[j] += 4.2
    return adjustments


def score_candidate(cand: Candidate, extra_adj: float = 0.0) -> float:
    if cand.status_hint == "UNCERTAIN" or cand.normalized_value is None:
        return -10.0 + cand.confidence

    score = 0.0
    score += _ROLE_WEIGHTS.get(cand.semantic_role, 0.0)
    score += _TIER_WEIGHTS.get(cand.label_tier, 0.0)
    score += 1.5 * cand.completeness_score
    score += _KIND_WEIGHTS.get(cand.source_kind, 0.0)
    score += 0.8 * max(0.0, min(1.0, cand.confidence))
    if cand.is_vertical:
        score -= 0.65
    if cand.spatial_distance > 0.0:
        score -= min(0.85, cand.spatial_distance / 450.0)
    score += cand.extra_score + extra_adj
    return score


def _calibrate_confidence(winner: Candidate, conflict: bool, runner_up_close: bool) -> float:
    ocr_c = max(0.0, min(1.0, winner.confidence))
    if winner.status_hint == "UNCERTAIN":
        return round(ocr_c * 0.4, 4)

    conf = ocr_c
    if winner.semantic_role == "fallback":
        conf = min(ocr_c, 0.72)
    elif winner.semantic_role not in {"primary", "visual_title", "paired"}:
        conf = min(ocr_c, 0.65)

    if winner.is_vertical:
        conf = max(0.05, conf - 0.05)
    if conflict:
        conf = min(conf, 0.62)
    elif runner_up_close:
        conf = max(0.05, conf - 0.05)

    return round(max(0.05, min(0.999, conf)), 4)


def arbitrate_candidates(
    field_name: str,
    candidates: List[Candidate],
    explicit_label_seen: bool = False,
) -> Declaration:
    """Rank extracted candidates for *field_name* and emit a traceable Declaration."""
    valid_candidates = [
        c for c in candidates
        if c.status_hint == "FOUND" and c.normalized_value is not None and str(c.raw_value or "").strip()
    ]

    if not valid_candidates:
        uncertain_cands = [c for c in candidates if c.status_hint == "UNCERTAIN"]
        if uncertain_cands:
            best_u = max(uncertain_cands, key=lambda c: c.confidence)
            rev_stat = best_u.review_status
            if rev_stat is None and field_name in {"MANUFACTURING_DATE", "EXPIRY_DATE"}:
                rev_stat = "NEEDS_REVIEW"
            rej_u = [
                {
                    "raw_value": u.raw_value,
                    "normalized_value": str(u.normalized_value) if u.normalized_value is not None else None,
                    "source_image_id": u.source_image_id,
                    "semantic_role": u.semantic_role,
                    "label_tier": u.label_tier,
                    "score": round(score_candidate(u), 3),
                    "reason": u.reason or "uncertain_candidate",
                }
                for u in uncertain_cands[:6]
            ]
            return Declaration(
                field_name=field_name,
                raw_value=best_u.raw_value,
                normalized_value=None,
                normalized_unit=None,
                confidence=round(best_u.confidence * 0.4, 4),
                source_image_id=best_u.source_image_id,
                bounding_box=best_u.bounding_box,
                extraction_status="UNCERTAIN",
                source_text=best_u.source_text,
                source_block_indices=best_u.source_block_indices,
                selection_reason=(best_u.reason or "explicit_label_without_valid_value"),
                rejected_candidates=rej_u,
                review_status=rev_stat,
                value_bounding_box=best_u.value_bounding_box,
            )
        if explicit_label_seen:
            # Explicit date label without any readable value keeps extraction_status="MISSING"
            # (preserving Phase 1B isolation contract) while flagging review_status="NEEDS_REVIEW".
            is_date = field_name in {"MANUFACTURING_DATE", "EXPIRY_DATE"}
            heading = max((c for c in candidates if c.status_hint == "MISSING"),
                          key=lambda c: c.confidence, default=None)
            return Declaration(
                field_name=field_name,
                confidence=0.0,
                source_text=heading.source_text if heading else None,
                source_image_id=heading.source_image_id if heading else None,
                bounding_box=heading.bounding_box if heading else None,
                source_block_indices=heading.source_block_indices if heading else None,
                extraction_status="MISSING" if is_date else "UNCERTAIN",
                selection_reason="date_label_without_reliable_value" if is_date else "explicit_label_without_valid_value",
                rejected_candidates=[],
                review_status="NEEDS_REVIEW" if is_date else None,
            )
        return Declaration(
            field_name=field_name,
            confidence=0.0,
            extraction_status="MISSING",
            selection_reason="no_candidate_found",
            rejected_candidates=[],
        )

    sub_bonus = (
        _apply_product_name_subsumption_bonus(valid_candidates)
        if field_name == "PRODUCT_NAME"
        else {}
    )

    scored: List[Tuple[float, Candidate]] = [
        (score_candidate(c, sub_bonus.get(idx, 0.0)), c)
        for idx, c in enumerate(valid_candidates)
    ]
    # Deterministic tie-breaking: score desc, completeness desc, ocr confidence desc, earlier block idx
    scored.sort(
        key=lambda item: (
            round(item[0], 6),
            round(item[1].completeness_score, 4),
            round(item[1].confidence, 4),
            -(min(item[1].source_block_indices) if item[1].source_block_indices else 0),
        ),
        reverse=True,
    )

    winner_score, winner = scored[0]

    # Inspect incompatible runner-up candidates for rejection logging and genuine conflict detection
    rejected_logs: List[Dict[str, Any]] = []
    incompatible_competing: Optional[Tuple[float, Candidate]] = None

    for s, cand in scored[1:]:
        if _values_compatible(field_name, winner, cand):
            rej_reason = "same_or_subsumed_by_winner"
        elif cand.semantic_role in _DEMOTED_ROLES and winner.semantic_role not in _DEMOTED_ROLES:
            rej_reason = f"dominated_role:{cand.semantic_role}"
        else:
            rej_reason = f"lower_score({s:.2f}<{winner_score:.2f})"
            if incompatible_competing is None:
                incompatible_competing = (s, cand)

        if len(rejected_logs) < 6:
            rejected_logs.append(
                {
                    "raw_value": cand.raw_value,
                    "normalized_value": str(cand.normalized_value),
                    "source_image_id": cand.source_image_id,
                    "semantic_role": cand.semantic_role,
                    "label_tier": cand.label_tier,
                    "score": round(s, 3),
                    "reason": rej_reason,
                }
            )

    conflict = False
    runner_up_close = False
    if incompatible_competing is not None:
        ru_score, ru = incompatible_competing
        score_gap = winner_score - ru_score
        if score_gap < 1.25:
            runner_up_close = True
            # True conflict requires both sides to carry independent non-demoted explicit/primary evidence
            both_explicit = (
                winner.label_tier in {"strong", "medium"}
                and ru.label_tier in {"strong", "medium"}
                and winner.semantic_role not in _DEMOTED_ROLES
                and ru.semantic_role not in _DEMOTED_ROLES
            )
            if both_explicit and field_name in {
                "MRP", "NET_QUANTITY", "MANUFACTURING_DATE", "EXPIRY_DATE", "COUNTRY_OF_ORIGIN"
            }:
                conflict = True

    final_status = "CONFLICTING" if conflict else "FOUND"
    cal_conf = _calibrate_confidence(winner, conflict=conflict, runner_up_close=runner_up_close)

    sel_reason = winner.reason or f"role={winner.semantic_role},tier={winner.label_tier},score={winner_score:.2f}"
    if conflict and incompatible_competing:
        sel_reason = f"{sel_reason};conflict_with={incompatible_competing[1].normalized_value}"

    structured_value = winner.structured_value
    if field_name == "NET_QUANTITY" and not conflict and winner.normalized_unit:
        value, unit = quantity_for_comparison(winner.normalized_value, winner.normalized_unit)
        structured_value = {**(structured_value or {}), "comparison_quantity": {"value": value, "unit": unit}}

    return Declaration(
        field_name=field_name,
        raw_value=winner.raw_value,
        normalized_value=None if conflict else winner.normalized_value,
        normalized_unit=None if conflict else winner.normalized_unit,
        confidence=cal_conf,
        source_image_id=winner.source_image_id,
        bounding_box=winner.bounding_box,
        extraction_status=final_status,
        source_text=winner.source_text,
        source_block_indices=winner.source_block_indices or None,
        selection_reason=sel_reason,
        rejected_candidates=rejected_logs,
        structured_value=structured_value,
        review_status=("NEEDS_REVIEW" if conflict else winner.review_status),
        value_bounding_box=winner.value_bounding_box,
    )
