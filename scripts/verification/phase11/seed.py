import asyncio
import os
from app.db.session import AsyncSessionLocal
from app.models import User, Officer
from app.core.security import get_password_hash

async def seed():
    assert os.environ["POSTGRES_DB"] == "corpus_pass2_shadow"
    async with AsyncSessionLocal() as db:
        for letter, role in (('a', 'OFFICER'), ('b', 'OFFICER'), ('admin', 'ADMIN')):
            u = User(email=f'pass6-{letter}@example.com', name='Pass 6 Officer '+letter.upper(),
                     role=role, password_hash=get_password_hash(os.environ['P6_PASSWORD']), is_active=True)
            db.add(u)
            await db.flush()
            if role == 'OFFICER':
                db.add(Officer(user_id=u.id, badge_number='P6-'+letter))
        await db.commit()

asyncio.run(seed())
