from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.core.errors import AppError
from app.models import User
from app.models.enums import KycStatus
from app.repositories import user_repo
from app.schemas.profile import OnboardingIn, ProfileUpdateIn
from . import audit_service


def mask_pan(pan: str) -> str:
    """ABCDE1234F -> AB******4F. The full PAN is never stored."""
    return pan[:2] + "******" + pan[-2:]


def to_out(user: User) -> dict:
    p = user.profile
    return dict(user_id=user.id, email=user.email, phone=user.phone, full_name=p.full_name, client_id=p.client_id,
                dob=p.dob, pan_masked=p.pan_masked, risk_pref=p.risk_pref.value if p.risk_pref else None,
                avatar_url=p.avatar_url, kyc_status=p.kyc_status.value, kyc_verified_at=p.kyc_verified_at,
                onboarding_done=p.onboarding_done)


def onboard(db: Session, user: User, data: OnboardingIn) -> dict:
    p = user.profile
    if p.onboarding_done: raise AppError(409, "ONBOARDING_DONE", "Onboarding is already complete. Use PUT /profile to edit.")
    p.dob, p.pan_masked, p.risk_pref, p.avatar_url = data.dob, mask_pan(data.pan), data.risk_pref, data.avatar_url
    p.onboarding_done = True
    p.kyc_status, p.kyc_verified_at = KycStatus.VERIFIED, datetime.now(timezone.utc)   # mock KYC: instant approval
    audit_service.record(db, user.id, "ONBOARDING_COMPLETE", "profile", user.id, {"kyc": "VERIFIED (mock)"})
    db.commit()
    return to_out(user)


def update(db: Session, user: User, data: ProfileUpdateIn) -> dict:
    changes = data.model_dump(exclude_unset=True)
    if "phone" in changes and changes["phone"]:
        other = user_repo.by_phone(db, changes["phone"])
        if other and other.id != user.id: raise AppError(409, "PHONE_TAKEN", "This phone number is already registered.")
    if "phone" in changes: user.phone = changes.pop("phone")
    for field, value in changes.items():
        if field == "full_name" and value is None: continue
        setattr(user.profile, field, value.strip() if field == "full_name" else value)
    audit_service.record(db, user.id, "PROFILE_UPDATE", "profile", user.id, {"fields": list(data.model_dump(exclude_unset=True))})
    db.commit()
    return to_out(user)
