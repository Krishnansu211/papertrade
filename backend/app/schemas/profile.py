import re
from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator
from app.models.enums import RiskPref


def _check_dob(v: date) -> date:
    today = date.today()
    age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
    if age < 18: raise ValueError("You must be at least 18 years old")
    if age > 100: raise ValueError("Enter a valid date of birth")
    return v


def _check_avatar(v: Optional[str]) -> Optional[str]:
    if v and not re.match(r"^https?://", v): raise ValueError("Avatar must be an http(s) URL")
    return v or None


class OnboardingIn(BaseModel):
    dob: date
    pan: str = Field(description="Format: ABCDE1234F")
    risk_pref: RiskPref
    avatar_url: Optional[str] = Field(default=None, max_length=500)

    _dob = field_validator("dob")(_check_dob)
    _avatar = field_validator("avatar_url")(_check_avatar)

    @field_validator("pan")
    @classmethod
    def _pan(cls, v: str) -> str:
        v = v.strip().upper()
        if not re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", v): raise ValueError("PAN must look like ABCDE1234F")
        return v


class ProfileUpdateIn(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    risk_pref: Optional[RiskPref] = None
    avatar_url: Optional[str] = Field(default=None, max_length=500)
    phone: Optional[str] = None

    _avatar = field_validator("avatar_url")(_check_avatar)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        if v in (None, ""): return None
        if not re.fullmatch(r"[6-9]\d{9}", v): raise ValueError("Enter a 10-digit Indian mobile number")
        return v


class ProfileOut(BaseModel):
    user_id: int
    email: str
    phone: Optional[str]
    full_name: str
    client_id: str
    dob: Optional[date]
    pan_masked: Optional[str]
    risk_pref: Optional[str]
    avatar_url: Optional[str]
    kyc_status: str
    kyc_verified_at: Optional[datetime]
    onboarding_done: bool
