"""Read the current dossier declarations without rewriting extraction history."""

import re

from sqlalchemy import select

from app.models.workflow import DeclarationRevision
from app.services.workflow import effective_fields, revision_data

ELECTRONICS_TITLE = re.compile(r"\b(?:earphones?|headphones?|earbuds?|headsets?)\b", re.IGNORECASE)


async def declaration_summaries(db, inspections):
    if not inspections:
        return {}
    latest = await db.scalars(
        select(DeclarationRevision)
        .where(DeclarationRevision.inspection_id.in_([item.id for item in inspections]))
        .distinct(DeclarationRevision.inspection_id)
        .order_by(DeclarationRevision.inspection_id, DeclarationRevision.number.desc())
    )
    revisions = {revision.inspection_id: revision for revision in latest}
    summaries = {}
    for inspection in inspections:
        data = revision_data(revisions.get(inspection.id))
        fields = effective_fields(data)
        manufacturer = fields["MANUFACTURER"]
        name = manufacturer["value"]
        manufacturer_source = manufacturer["source"] if name else None
        # Lists and analytics group by name, without the address. An officer who edits only
        # the address keeps the extracted name in front of it.
        extracted = next((str(d["raw_value"]).rstrip(" ,") for d in data["ocr"].get("declarations", [])
                          if d["field_name"] == "MANUFACTURER" and d.get("raw_value") and d.get("address")), None)
        if extracted and (manufacturer_source == "OCR" or str(name).startswith(extracted + ", ")):
            name = extracted
        if not name and manufacturer["source"] != "OFFICER" and inspection.manufacturer is not None:
            name = inspection.manufacturer.name
            manufacturer_source = "REGISTERED"

        title = fields["PRODUCT_NAME"]["value"] or inspection.product_name_ai
        category = inspection.product_category_ai
        keywords = {signal for signal in inspection.signals or () if signal.startswith("keyword:")}
        # The legacy heuristic resolved the floor/model tie by taxonomy order.
        # Apply the printed title to that known ambiguous pattern at read time.
        if category == "HOUSEHOLD" and keywords == {"keyword:floor", "keyword:model"}:
            category = "ELECTRONICS" if title and ELECTRONICS_TITLE.search(str(title)) else "UNKNOWN"

        summaries[inspection.id] = {
            "manufacturer_name": str(name) if name else None,
            "manufacturer_source": manufacturer_source,
            "product_category_ai": category,
            "product_name_ai": str(title) if title else None,
        }
    return summaries
