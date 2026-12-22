from uuid import UUID

from pydantic import BaseModel, EmailStr, Field
from app.schemas.user import UserResponse

class SessionLogin(BaseModel):
    session_id: UUID
    expires_in: int
    user: UserResponse

class TokenData(BaseModel):
    username: str | None = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserRegister(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=255)
