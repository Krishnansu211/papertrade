import random
from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.errors import AppError
from app.core.money import fmt_rupees
from app.core import security
from app.models import User, Profile, Account, WalletLedger, Watchlist, RefreshToken
from app.models.enums import KycStatus, LedgerType, UserStatus
from app.repositories import user_repo
from app.schemas.auth import RegisterIn, TokenOut

BAD_LOGIN = AppError(401, "INVALID_CREDENTIALS", "Incorrect email or password.")


def _new_client_id(db: Session) -> str:
    while True:
        cid = f"PT{random.randint(100000, 999999)}"
        if not user_repo.client_id_taken(db, cid): return cid


def issue_tokens(db: Session, user: User, user_agent: Optional[str] = None) -> TokenOut:
    raw, hashed = security.new_refresh_token()
    db.add(RefreshToken(user_id=user.id, token_hash=hashed, user_agent=(user_agent or "")[:255],
                        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_DAYS)))
    db.commit()
    return TokenOut(access_token=security.create_access_token(user.id, user.role.value), refresh_token=raw,
                    expires_in=settings.ACCESS_TOKEN_MINUTES * 60)


def register(db: Session, data: RegisterIn, user_agent: Optional[str] = None) -> TokenOut:
    email = data.email.lower()
    if user_repo.by_email(db, email): raise AppError(409, "EMAIL_TAKEN", "An account with this email already exists.")
    if data.phone and user_repo.by_phone(db, data.phone): raise AppError(409, "PHONE_TAKEN", "This phone number is already registered.")
    try:   # everything below is ONE transaction: all rows are created or none are
        user = User(email=email, phone=data.phone, password_hash=security.hash_password(data.password))
        db.add(user); db.flush()
        db.add(Profile(user_id=user.id, full_name=data.full_name.strip(), client_id=_new_client_id(db), kyc_status=KycStatus.PENDING))
        cash = settings.START_CASH_PAISE
        db.add(Account(user_id=user.id, cash_paise=cash, blocked_paise=0))
        db.add(WalletLedger(user_id=user.id, entry_type=LedgerType.DEPOSIT, amount_paise=cash, balance_after_paise=cash,
                            ref_type="signup", note="Welcome virtual funds"))
        db.add(Watchlist(user_id=user.id, name="My Watchlist"))
        db.flush()
    except IntegrityError:
        db.rollback(); raise AppError(409, "ACCOUNT_EXISTS", "Could not create the account. Email or phone already in use.")
    return issue_tokens(db, user, user_agent)


def login(db: Session, email: str, password: str, user_agent: Optional[str] = None) -> TokenOut:
    user = user_repo.by_email(db, email)
    if not user or not security.verify_password(password, user.password_hash): raise BAD_LOGIN
    if user.status != UserStatus.ACTIVE: raise AppError(403, "ACCOUNT_BLOCKED", "This account is blocked.")
    user.last_login_at = datetime.now(timezone.utc)
    return issue_tokens(db, user, user_agent)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def refresh(db: Session, raw: str, user_agent: Optional[str] = None) -> TokenOut:
    """Rotation: the old refresh token is revoked and a new pair is issued."""
    tok = user_repo.refresh_by_hash(db, security.hash_token(raw))
    if not tok or tok.revoked_at or _aware(tok.expires_at) < datetime.now(timezone.utc):
        raise AppError(401, "INVALID_REFRESH_TOKEN", "Session expired. Please log in again.")
    user = user_repo.by_id(db, tok.user_id)
    if not user or user.status != UserStatus.ACTIVE: raise AppError(401, "INVALID_REFRESH_TOKEN", "Session expired. Please log in again.")
    tok.revoked_at = datetime.now(timezone.utc)
    return issue_tokens(db, user, user_agent)


def logout(db: Session, raw: str) -> None:
    tok = user_repo.refresh_by_hash(db, security.hash_token(raw))
    if tok and not tok.revoked_at:
        tok.revoked_at = datetime.now(timezone.utc); db.commit()


def me(db: Session, user: User) -> dict:
    acc, prof = user_repo.account_of(db, user.id), user.profile
    return dict(id=user.id, email=user.email, role=user.role.value, full_name=prof.full_name, client_id=prof.client_id,
                kyc_status=prof.kyc_status.value, onboarding_done=prof.onboarding_done, cash_paise=acc.cash_paise,
                blocked_paise=acc.blocked_paise, cash_rupees=fmt_rupees(acc.cash_paise))
