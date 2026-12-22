"""Typed evidence and deterministic, non-decision-grade candidate findings."""

from calendar import monthrange
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, model_validator


EVALUATOR = Path(__file__).resolve()
CONTENT = (EVALUATOR.parents[1] / "legal/remediation_review_v1.json").read_bytes()
RULEBOOK = json.loads(CONTENT)
if sha256(EVALUATOR.read_bytes()).hexdigest() != RULEBOOK["evaluator_sha256"]:
    raise ValueError("Candidate evaluator digest does not match the rulebook")
VERSION = f'{RULEBOOK["version"]}:{sha256(CONTENT).hexdigest()}'
UNKNOWN = "EVIDENCE_MISSING"
CONFLICT = "EVIDENCE_CONFLICTING"
INVALID = "EVIDENCE_INVALID"
UNVERIFIED = "EVIDENCE_UNVERIFIED"
UNCERTAIN = {UNKNOWN, CONFLICT, INVALID, UNVERIFIED}
Text = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=400)]
Hash = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Unit = Literal["g", "kg", "ml", "L", "mm", "cm", "m", "cm2", "m2"]
UNIT_FACTORS = {
    "g": ("g", 1), "kg": ("g", 1000), "ml": ("ml", 1), "L": ("ml", 1000),
    "mm": ("mm", 1), "cm": ("mm", 10), "m": ("mm", 1000), "cm2": ("cm2", 1), "m2": ("cm2", 10000),
}
JURISDICTIONS = frozenset("AN AP AR AS BR CH CT DH DL GA GJ HP HR JH JK KA KL LA LD MH ML MN MP MZ NL OD PB PY RJ SK TN TR TS UK UP WB".split())


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class BooleanValue(StrictModel):
    kind: Literal["boolean"]
    value: Annotated[bool, Field(strict=True)]


class TextValue(StrictModel):
    kind: Literal["text"]
    value: Text


def iso_date(value):
    if type(value) is str and len(value) == 10:
        try:
            parsed = date.fromisoformat(value)
            if parsed.isoformat() == value and parsed.year <= 9998:
                return parsed
        except ValueError:
            pass
    raise ValueError("Enter a calendar date as YYYY-MM-DD")


CalendarDate = Annotated[date, BeforeValidator(iso_date)]


class DateValue(StrictModel):
    kind: Literal["date"]
    value: CalendarDate


class QuantityValue(StrictModel):
    kind: Literal["quantity"]
    value: Annotated[Decimal, Field(gt=0, max_digits=15, decimal_places=6)]
    unit: Unit
    surface: Text | None = None

    @model_validator(mode="before")
    @classmethod
    def require_decimal_string(cls, data):
        if isinstance(data, dict) and not isinstance(data.get("value"), str):
            raise ValueError("Enter quantity as a decimal string")
        return data


Value = Annotated[BooleanValue | TextValue | DateValue | QuantityValue, Field(discriminator="kind")]


class Listing(StrictModel):
    listing_id: Text
    seller_id: Text
    observed_at: AwareDatetime


class Binding(StrictModel):
    dossier_id: UUID
    product_id: UUID
    package_id: UUID
    layer: Literal["ROOT"]
    jurisdiction: Annotated[str, StringConstraints(pattern=r"^IN-[A-Z]{2}$")]
    event_basis: Literal["pcr_retail_event", "cosmetic_supply_event", "food_labelling_event",
                         "filing_event", "listing_event", "advertising_event", "enforcement_event"]
    event_date: CalendarDate
    declaration_revision: Annotated[int, Field(strict=True, ge=0)]
    evidence_revision: Annotated[int, Field(strict=True, ge=1)]
    rulebook_version: Text
    listing: Listing | None = None

    @model_validator(mode="after")
    def validate_scope(self):
        if self.jurisdiction[3:] not in JURISDICTIONS:
            raise ValueError("Jurisdiction must identify an Indian State or Union Territory")
        if self.event_basis == "listing_event" and not self.listing:
            raise ValueError("Listing events require listing and seller identities")
        if self.listing and self.listing.observed_at.astimezone(ZoneInfo("Asia/Kolkata")).date() != self.event_date:
            raise ValueError("Local listing observation date must match the legal event")
        return self


class Fact(StrictModel):
    key: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_.-]{0,99}$")]
    value: Value
    source_id: UUID
    source_sha256: Hash
    role: Literal["PACKAGE", "QR", "MEASUREMENT", "DOCUMENT", "LISTING"]
    captured_on: CalendarDate
    region: tuple[float, float, float, float] | None = None
    page: Literal[1] | None = None
    qr_payload: Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=2048)] | None = None
    qr_source_id: UUID | None = None
    note: Text
    verified: Annotated[bool, Field(strict=True)]

    @model_validator(mode="after")
    def validate_locator(self):
        if self.region is not None:
            x1, y1, x2, y2 = self.region
            if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
                raise ValueError("Region must be a nonempty normalized rectangle")
        if self.role == "MEASUREMENT" and (not isinstance(self.value, QuantityValue) or not self.value.surface):
            raise ValueError("Measurements need a quantity, unit and surface")
        if self.role == "QR" and (self.region is None or (self.value.value is not False and self.qr_payload is None)):
            raise ValueError("A QR observation needs the code region and any successfully decoded payload")
        if self.role != "QR" and self.qr_payload is not None:
            raise ValueError("Decoded payload belongs to a QR observation")
        if self.key == "printed_scan_instruction" and self.value.value is True and self.qr_source_id is None:
            raise ValueError("Identify the QR source referred to by the printed instruction")
        if self.key != "printed_scan_instruction" and self.qr_source_id is not None:
            raise ValueError("A QR source link belongs to a printed scan instruction")
        return self


class Submission(StrictModel):
    binding: Binding
    facts: Annotated[list[Fact], Field(min_length=1, max_length=100)]


def json_value(value):
    if isinstance(value, QuantityValue):
        unit, factor = UNIT_FACTORS[value.unit]
        return (value.value * factor, unit, value.surface)
    return value.value


def evidence_record(fact):
    record = fact.model_dump(mode="json")
    if isinstance(fact.value, QuantityValue):
        value, unit, surface = json_value(fact.value)
        record["normalized_value"] = {"value": format(value.normalize(), "f"), "unit": unit, "surface": surface}
    else:
        record["normalized_value"] = record["value"]["value"]
    return record


def types_in(expression):
    if type(expression) is str:
        return {expression: "text" if expression == "printed_sweetener_warning_matches" else "boolean"}
    if type(expression) is bool:
        return {}
    operator, values = next(iter(expression.items()))
    if operator in {"all", "any"}:
        return {key: kind for item in values for key, kind in types_in(item).items()}
    if operator == "when":
        key, passed, otherwise = values
        return {key: "boolean", **types_in(passed), **(types_in(otherwise) if otherwise is not None else {})}
    if operator == "from_date":
        return {**types_in(values[1]), **types_in(values[2])}
    if operator in {"date_order", "fiscal_years"}:
        return {key: "date" for key in values[:2]}
    if operator == "same":
        return dict.fromkeys(values, "text")
    if operator == "one_of":
        return {values[0]: "text"}
    if operator == "at_most":
        return {values[0]: "quantity"}
    raise ValueError(f"Unknown expression {operator}")


def rule_inputs(item):
    rule = item["bounded_rule"] or item["rule"]
    if not rule:
        return {}
    keys = {rule["date_basis"]: "date", **dict.fromkeys(rule["scope"], "boolean"),
            **dict.fromkeys(rule.get("review_preconditions", []), "boolean"),
            **dict.fromkeys(rule.get("evidence_observations", []), "boolean")}
    for expression in rule.get("checks", {}).values():
        keys.update(types_in(expression))
    if "quantity_exemption" in rule:
        keys.update(physical_form="text", net_content="quantity")
    return keys


def evidence_role(key, basis, kind):
    if key.startswith("qr_"):
        return "QR"
    if kind == "quantity":
        return "MEASUREMENT"
    if key.startswith("listing_") or key == "consumer_knows_type_and_quantity":
        return "LISTING"
    if key.startswith(("printed_", "outer_", "label_", "accessible_inner_")):
        return "PACKAGE"
    return "DOCUMENT"


ITEMS = {item["id"]: item for item in RULEBOOK["obligations"]}


def schema(item):
    rule = item["bounded_rule"] or item["rule"]
    if not rule:
        return {}
    basis = rule["date_basis"]
    return {key: {"kind": kind, "role": evidence_role(key, basis, kind),
                  "condition": "scope" if key in rule["scope"] or key == basis else "finding"}
            for key, kind in rule_inputs(item).items()}


WARNING = "not recommended for phenylketonurics; for children; pregnant or lactating women"


def combine(values, disjunction=False):
    decisive = disjunction
    if any(value is decisive for value in values):
        return decisive
    for issue in (CONFLICT, INVALID, UNVERIFIED, UNKNOWN):
        if issue in values:
            return issue
    return not decisive


def evaluate_expression(expression, get, event):
    if type(expression) is bool:
        return expression
    if type(expression) is str:
        value = get(expression)
        if expression == "printed_sweetener_warning_matches" and value not in UNCERTAIN:
            return " ".join(value.lower().rstrip(".").split()) == WARNING
        return value
    operator, args = next(iter(expression.items()))
    if operator in {"all", "any"}:
        return combine([evaluate_expression(item, get, event) for item in args], operator == "any")
    if operator == "from_date":
        start, passed, otherwise = args
        return evaluate_expression(passed if event >= date.fromisoformat(start) else otherwise, get, event)
    if operator == "when":
        condition, passed, otherwise = args
        observed = get(condition)
        if type(observed) is not bool:
            return observed
        return evaluate_expression(passed if observed else otherwise, get, event) if observed or otherwise is not None else True
    value = get(args[0])
    if value in UNCERTAIN:
        return value
    if operator == "one_of":
        return value in args[1]
    if operator == "at_most":
        return value[0] <= args[2] if value[1] == args[1] else False
    other = get(args[1])
    if other in UNCERTAIN:
        return other
    if operator == "same":
        return " ".join(value.casefold().split()) == " ".join(other.casefold().split())
    if operator == "fiscal_years":
        first_year = other.year - (other.month < 4) - 7
        return value <= date(first_year, 4, 1)
    days, months = args[2:]
    if days is not None:
        limit = value + timedelta(days=days)
    else:
        year, month_index = divmod(value.year * 12 + value.month - 1 + months, 12)
        month = month_index + 1
        limit = date(year, month, min(value.day, monthrange(year, month)[1]))
    return value <= other <= limit


def finding(item, binding, facts):
    rule = item["bounded_rule"] or item["rule"]
    result = {"id": item["id"], "citation": item["citation"], "review_question": item["open_question"],
              "audit_code": item["audit_code"], "required_evidence": item["required_evidence"],
              "expected_facts": schema(item), "facts": {}, "checks": {}, "decision_grade": False}
    if not rule:
        if item["audit_code"] == "H":
            history = item["history"]
            result["track"] = history["track"]
            result["history"] = history
            result["effective_from"] = item["effective_from"]
            start = item["effective_from"]
            end = item["effective_to_exclusive"]
            result["effective_to_exclusive"] = end
            appropriate_date = binding.event_basis == history["basis"]
            if history.get("superseded_before_start") or (appropriate_date and end and binding.event_date >= date.fromisoformat(end)):
                result["state"] = "RULE_SUPERSEDED"
            elif appropriate_date and start and binding.event_date < date.fromisoformat(start):
                result["state"] = "DATE_OUTSIDE_OPERATIVE_INTERVAL"
            else:
                result["state"] = {"historical": "HISTORICAL_REFERENCE", "amendment": "AMENDMENT_RECORD",
                                   "administrative": "ADMINISTRATIVE_RECORD", "routing": "STATUTORY_ROUTING"}[history["track"]]
        else:
            result["state"] = "INTERPRETATION_UNRESOLVED" if item["audit_code"] == "R" else "SOURCE_RECONCILIATION_REQUIRED"
        return result

    def get(key):
        entries = facts.get(key, [])
        verified = [fact for fact in entries if fact.verified]
        values = [json_value(fact.value) for fact in verified]
        state = (UNKNOWN if not entries else UNVERIFIED if not values
                 else CONFLICT if any(value != values[0] for value in values) else "OBSERVED")
        if verified and verified[0].role == "QR" and state == "OBSERVED":
            links = {fact.qr_source_id for fact in facts.get("printed_scan_instruction", [])
                     if fact.verified and fact.value.value is True}
            locations = {(fact.source_id, fact.region, fact.qr_payload) for fact in verified}
            if len(locations) != 1:
                state = CONFLICT
            elif verified[0].source_id not in links:
                state = INVALID
        result["facts"][key] = state
        return values[0] if state == "OBSERVED" else state

    def finish(state):
        result["state"] = state
        return result

    result["track"] = rule.get("track", "package")
    basis = rule["date_basis"]
    if binding.event_basis != basis:
        return finish("EVENT_BASIS_UNRESOLVED")
    event = get(basis)
    if event in UNCERTAIN:
        return finish(event)
    start = item["effective_from"]
    end = item["effective_to_exclusive"]
    if start and event < date.fromisoformat(start):
        return finish("DATE_OUTSIDE_OPERATIVE_INTERVAL")
    if end and event >= date.fromisoformat(end):
        return finish("RULE_SUPERSEDED")
    for key in rule.get("review_preconditions", []):
        if get(key) is not True:
            return finish("SCOPE_UNKNOWN")
    scope = [value is expected if type(value := get(key)) is bool else value
             for key, expected in rule["scope"].items()]
    applicable = combine(scope)
    if applicable is False:
        return finish("CONFIRMED_NOT_APPLICABLE")
    if applicable is not True:
        return finish(applicable if applicable != UNKNOWN else "SCOPE_UNKNOWN")
    result["applicability"] = "CONFIRMED_APPLICABLE"

    if limits := rule.get("quantity_exemption"):
        form, quantity = get("physical_form"), get("net_content")
        unresolved = next((issue for issue in (CONFLICT, INVALID, UNVERIFIED, UNKNOWN) if issue in (form, quantity)), None)
        if unresolved:
            return finish("EXEMPTION_NOT_ESTABLISHED" if unresolved == UNKNOWN else unresolved)
        limit = limits.get(form)
        if not limit or limit["unit"] != quantity[1]:
            return finish("EXEMPTION_NOT_ESTABLISHED")
        return finish("CONFIRMED_EXEMPTION" if quantity[0] <= limit["maximum"] else "EXEMPTION_UNAVAILABLE")

    checks = {key: evaluate_expression(value, get, event) for key, value in rule.get("checks", {}).items()}
    checks.update({key: get(key) for key in rule.get("evidence_observations", [])})
    result["checks"] = checks
    if item["audit_code"] == "R":
        return finish("INTERPRETATION_UNRESOLVED")
    effect = rule.get("effect")
    overall = combine(list(checks.values()))
    if overall in UNCERTAIN:
        return finish("EXEMPTION_NOT_ESTABLISHED" if effect == "exemption" and overall == UNKNOWN else overall)
    if effect in {"exemption", "partial_exemption"}:
        return finish("CONFIRMED_EXEMPTION" if overall else "EXEMPTION_UNAVAILABLE")
    if effect == "carve_out":
        return finish("EXEMPTION_UNAVAILABLE")
    positive = "DOCUMENTARY_CHECK_SUPPORTED" if result["track"] == "administrative" else "EVIDENCE_SUPPORTS_REQUIREMENT"
    negative = "DOCUMENTARY_CHECK_NOT_SUPPORTED" if result["track"] == "administrative" else "EVIDENCE_SUPPORTS_NONCONFORMITY"
    return finish(positive if overall else negative)
