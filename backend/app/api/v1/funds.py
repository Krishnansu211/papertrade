from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.api.deps import get_current_user, require_kyc
from app.core.db import get_db
from app.models import User
from app.models.enums import LedgerType
from app.schemas.wallet import AmountIn, BalanceOut, LedgerPage
from app.services import wallet_service

router = APIRouter(prefix="/funds", tags=["Funds"])


@router.get("/balance", response_model=BalanceOut)
def get_balance(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return wallet_service.balance(db, user.id)


@router.post("/add", response_model=BalanceOut)
def add_funds(body: AmountIn, user: User = Depends(require_kyc), db: Session = Depends(get_db)):
    """Adds virtual money. Needs completed onboarding (KYC)."""
    return wallet_service.add_funds(db, user.id, body)


@router.post("/withdraw", response_model=BalanceOut)
def withdraw(body: AmountIn, user: User = Depends(require_kyc), db: Session = Depends(get_db)):
    return wallet_service.withdraw(db, user.id, body)


@router.get("/ledger", response_model=LedgerPage)
def get_ledger(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0), entry_type: Optional[LedgerType] = None,
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Newest first. Every rupee movement is listed here."""
    return wallet_service.ledger(db, user.id, limit, offset, entry_type)
