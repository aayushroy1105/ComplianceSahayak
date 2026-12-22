"""Create fresh officer accounts in the dedicated demo database."""
import asyncio
import json
from pathlib import Path
import secrets
import sys

from sqlalchemy import select
from app.backend_api import app  # Register the backend's ORM models.
from app.core.security import get_password_hash
from app.db.session import AsyncSessionLocal, engine
from app.models import Officer, User


async def seed(state):
    credentials = state / "demo-logins.json"
    if credentials.exists():
        raise SystemExit("Demo accounts were already seeded")
    accounts = [{"email": f"officer-{label}@demo.example.com", "password": secrets.token_urlsafe(24)}
                for label in ("one", "two")]
    async with AsyncSessionLocal() as db:
        if await db.scalar(select(User.id).limit(1)) is not None:
            raise SystemExit("Seed requires an empty demo user table")
        with credentials.open("x") as stream:
            json.dump(accounts, stream, indent=2)
        try:
            for number, account in enumerate(accounts, start=1):
                officer = User(name=f"Demonstration Officer {number}", email=account["email"],
                               password_hash=get_password_hash(account["password"]), role="OFFICER", is_active=True)
                db.add(officer)
                await db.flush()
                db.add(Officer(user_id=officer.id, badge_number=f"DEMO-{number}"))
            await db.commit()
        except BaseException:
            # Keep generated credentials if the database commit outcome is ambiguous.
            print("Seed interrupted. Check the database before retrying.", file=sys.stderr)
            raise
    await engine.dispose()
    print(f"Two synthetic officer accounts created. Private login file: {credentials}")


if __name__ == "__main__":
    asyncio.run(seed(Path(sys.argv[1])))
