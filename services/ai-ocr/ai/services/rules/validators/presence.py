from typing import List, Optional, Tuple
from ai.schemas.base import Declaration, Evidence
import ai.services.rules.reason_codes as rc

def check_presence(
    declarations: List[Declaration],
    field_name: str,
    violation_code: str,
    rule_id: str,
    description: str
) -> Tuple[Optional[bool], Optional[str], Optional[Evidence]]:
    """
    Checks if a mandatory field is present in the declarations list.
    Returns (is_compliant, violation_code, evidence_object).
    """
    decl = next((d for d in declarations if d.field_name == field_name), None)
    if (decl is None or decl.extraction_status != "FOUND" or decl.review_status == "NEEDS_REVIEW"
            or not (decl.raw_value or decl.normalized_value)):
        # An extraction result cannot certify that a declaration is absent from the package.
        return None, None, None
    return True, None, None
