from uuid import UUID

from pydantic import BaseModel
from app.schemas.user import UserResponse

class SessionLogin(BaseModel):
    session_id: UUID
    expires_in: int
    user: UserResponse
