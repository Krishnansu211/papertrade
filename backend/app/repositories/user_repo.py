from typing import Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import User, Profile, Account, RefreshToken


def by_email(db: Session, email: str) -> Optional[User]:
    return db.scalar(select(User).where(User.email == email.lower()))


def by_phone(db: Session, phone: str) -> Optional[User]:
    return db.scalar(select(User).where(User.phone == phone))


def by_id(db: Session, user_id: int) -> Optional[User]:
    return db.get(User, user_id)


def client_id_taken(db: Session, client_id: str) -> bool:
    return db.scalar(select(Profile.user_id).where(Profile.client_id == client_id)) is not None


def account_of(db: Session, user_id: int) -> Optional[Account]:
    return db.get(Account, user_id)


def refresh_by_hash(db: Session, token_hash: str) -> Optional[RefreshToken]:
    return db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
