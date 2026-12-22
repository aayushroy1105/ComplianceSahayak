"""Coordinate ruleset activation with assessment, decision and lock transactions."""
from fastapi import HTTPException
from sqlalchemy import select, update

from app.models.inspection import Inspection
from app.models.workflow import LegalRuleset
from app.services import gazette_review, provisional_review

BUNDLED_VERSION = "PCR evidence review 2026-11-27 v2"
SUPPORTED_VERSIONS = frozenset({BUNDLED_VERSION, provisional_review.VERSION, *gazette_review.CATALOGUES})


async def active_ruleset(db, *, serialize=False):
    query = select(LegalRuleset.version).where(LegalRuleset.id == 1)
    if serialize:
        query = query.with_for_update(read=True)
    version = await db.scalar(query)
    if not version:
        raise HTTPException(503, "No active legal ruleset")
    return version


async def activate_ruleset(db, version):
    """Activate once. Caller commits; acquire this lock before any dossier lock."""
    row = await db.scalar(select(LegalRuleset).where(LegalRuleset.id == 1).with_for_update()
                          .execution_options(populate_existing=True))
    if row is None:
        raise RuntimeError("Apply the legal ruleset migration first")
    if row.version == version:
        return False
    if not isinstance(version, str) or not version.strip() or len(version) > 120:
        raise ValueError("Invalid legal ruleset version")
    if version in row.activated_versions:
        raise ValueError("Use a new immutable version for a rollback of legal content")
    row.version = version
    row.activated_versions = [*row.activated_versions, version]
    await db.execute(update(Inspection).where(Inspection.assessment_state == "CURRENT")
                     .values(assessment_state="STALE", compliance_status=None))
    return True


if __name__ == "__main__":
    import argparse
    import asyncio
    from app.db.session import AsyncSessionLocal
    from app.backend_api import app  # Register ORM relationships.

    parser = argparse.ArgumentParser(description="Activate the ruleset bundled with this backend release.")
    parser.add_argument("--activate", action="store_true", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--gazette-review", action="store_true", help="Activate the partial Gazette review catalogue")
    mode.add_argument("--provisional-review", action="store_true", help="Select the provisional manual-review catalogue")
    args = parser.parse_args()

    target_version = BUNDLED_VERSION
    if args.gazette_review:
        target_version = gazette_review.VERSION
    elif args.provisional_review:
        target_version = provisional_review.VERSION

    async def main():
        async with AsyncSessionLocal() as db:
            changed = await activate_ruleset(db, target_version)
            await db.commit()
            print(f"{'Activated' if changed else 'Already active'}: {target_version}")

    asyncio.run(main())
