from typing import Optional
from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.db import get_db
from app.models import User
from app.schemas.auth import LoginIn, MeOut, RefreshIn, RegisterIn, TokenOut
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db), user_agent: Optional[str] = Header(None)):
    """Creates the user, profile, client ID, wallet with virtual funds and default watchlist, then logs you in."""
    return auth_service.register(db, body, user_agent)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db), user_agent: Optional[str] = Header(None)):
    return auth_service.login(db, body.email, body.password, user_agent)


@router.post("/refresh", response_model=TokenOut)
def refresh(body: RefreshIn, db: Session = Depends(get_db), user_agent: Optional[str] = Header(None)):
    return auth_service.refresh(db, body.refresh_token, user_agent)


@router.post("/logout")
def logout(body: RefreshIn, db: Session = Depends(get_db)):
    auth_service.logout(db, body.refresh_token)
    return {"ok": True}


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return auth_service.me(db, user)
