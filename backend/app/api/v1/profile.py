from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.db import get_db
from app.models import User
from app.schemas.profile import OnboardingIn, ProfileOut, ProfileUpdateIn
from app.services import profile_service

router = APIRouter(prefix="/profile", tags=["Profile"])


@router.get("", response_model=ProfileOut)
def get_profile(user: User = Depends(get_current_user)):
    return profile_service.to_out(user)


@router.post("/onboarding", response_model=ProfileOut)
def onboarding(body: OnboardingIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Complete your profile (DOB, PAN, risk preference). Mock KYC is approved instantly."""
    return profile_service.onboard(db, user, body)


@router.put("", response_model=ProfileOut)
def update_profile(body: ProfileUpdateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return profile_service.update(db, user, body)
