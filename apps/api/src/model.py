"""Pydantic request/response schemas for the Pastebin API."""
from pydantic import BaseModel, Field, validator
from typing import Optional, Literal
import os

MAX_PASTE_BYTES = int(os.getenv("MAX_PASTE_BYTES", 1048576))
MAX_TTL_SEC = int(os.getenv("MAX_TTL_SEC", 2592000))

class CreatePasteRequest(BaseModel):
    content: str = Field(..., max_length=MAX_PASTE_BYTES)
    ttl_sec: Optional[int] = Field(None, ge=1, le=MAX_TTL_SEC)
    burn_after_read: Optional[bool] = False
    title: Optional[str] = Field(None, max_length=200)
    syntax: Optional[str] = Field("plain", max_length=50)

    @validator('content')
    def validate_content_size(cls, v):
        if len(v.encode('utf-8')) > MAX_PASTE_BYTES:
            raise ValueError(f'Content exceeds {MAX_PASTE_BYTES} bytes')
        return v

class UpdatePasteRequest(BaseModel):
    content: str = Field(..., max_length=MAX_PASTE_BYTES)
    ttl_sec: Optional[int] = Field(None, ge=1, le=MAX_TTL_SEC)
    title: Optional[str] = Field(None, max_length=200)
    syntax: Optional[str] = Field(None, max_length=50)

    @validator('content')
    def validate_content_size(cls, v):
        if len(v.encode('utf-8')) > MAX_PASTE_BYTES:
            raise ValueError(f'Content exceeds {MAX_PASTE_BYTES} bytes')
        return v

class CreatePasteResponse(BaseModel):
    id: str
    expires_at: Optional[int]

class UpdatePasteResponse(BaseModel):
    updated: bool
    expires_at: Optional[int]

class GetPasteResponse(BaseModel):
    id: str
    content: str
    created_at: int
    expires_at: Optional[int]
    burn_after_read: bool
    title: Optional[str]
    syntax: str

class ErrorResponse(BaseModel):
    error: str
    details: Optional[str] = None
