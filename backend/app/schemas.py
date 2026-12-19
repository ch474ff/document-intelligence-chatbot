from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserResponse(BaseModel):
    id: int
    name: str
    email: EmailStr
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentResponse(BaseModel):
    id: int
    user_id: int
    filename: str
    content_type: str | None
    file_size: int | None
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class DocumentProcessResponse(BaseModel):
    id: int
    filename: str
    status: str
    segments_extracted: int
    character_count: int
    preview: str