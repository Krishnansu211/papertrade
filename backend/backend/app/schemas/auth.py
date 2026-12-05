import re
from typing import Optional
from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    phone: Optional[str] = None

    @field_validator("password")
    @classmethod
    def _password_rules(cls, v: str) -> str:
        if len(v.encode()) > 72: raise ValueError("Password is too long")
        if not (re.search(r"[A-Za-z]", v) and re.search(r"\d", v)): raise ValueError("Password must contain a letter and a number")
        return v

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        if v in (None, ""): return None
        if not re.fullmatch(r"[6-9]\d{9}", v): raise ValueError("Enter a 10-digit Indian mobile number")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int          # seconds


class MeOut(BaseModel):
    id: int
    email: str
    role: str
    full_name: str
    client_id: str
    kyc_status: str
    onboarding_done: bool
    cash_paise: int
    blocked_paise: int
    cash_rupees: str
