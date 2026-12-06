from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.api.deps import get_current_user, require_kyc
from app.core.db import get_db
from app.models import User
from app.models.enums import MfCategory, MfPlan
from app.schemas.mf import (BuyIn, MfHoldingsOut, MfOrderOut, MfOrderPage, NavPoint, RedeemIn, SchemeDetailOut, SchemePage, SipIn, SipOut, SipPatch)
from app.services import mf_service as svc, sip_service

router = APIRouter(prefix="/mutual-funds", tags=["Mutual Funds"])
# Order matters: fixed paths (holdings, orders, sips) must come before /{code}.


@router.get("", response_model=SchemePage)
def list_funds(category: Optional[MfCategory] = None, plan: Optional[MfPlan] = None, q: Optional[str] = Query(None, max_length=60),
               limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    """Browse funds with their latest NAV. Public."""
    return svc.list_schemes(db, category, plan, q, limit, offset)


@router.get("/holdings", response_model=MfHoldingsOut)
def holdings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.holdings(db, user.id)


@router.get("/orders", response_model=MfOrderPage)
def orders(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.orders(db, user.id, limit, offset)


@router.get("/sips", response_model=List[SipOut])
def list_sips(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return sip_service.list_sips(db, user)


@router.patch("/sips/{sip_id}", response_model=SipOut)
def update_sip(sip_id: int, body: SipPatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Pause or resume a SIP."""
    return sip_service.set_status(db, user, sip_id, body.status)


@router.delete("/sips/{sip_id}", response_model=SipOut)
def cancel_sip(sip_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return sip_service.cancel(db, user, sip_id)


@router.get("/{code}", response_model=SchemeDetailOut)
def fund_detail(code: int, db: Session = Depends(get_db)):
    """NAV plus 1m / 3m / 6m / 1y returns. Public."""
    return svc.scheme_detail(db, code)


@router.get("/{code}/nav", response_model=List[NavPoint])
def nav_history(code: int, days: int = Query(365, ge=5, le=400), db: Session = Depends(get_db)):
    return svc.nav_history(db, code, days)


@router.post("/{code}/buy", response_model=MfOrderOut, status_code=201)
def buy(code: int, body: BuyIn, user: User = Depends(require_kyc), db: Session = Depends(get_db)):
    """One-time purchase at the latest NAV."""
    return svc.buy(db, user, code, body)


@router.post("/{code}/redeem", response_model=MfOrderOut, status_code=201)
def redeem(code: int, body: RedeemIn, user: User = Depends(require_kyc), db: Session = Depends(get_db)):
    """Sell units. Send exactly one of: units, amount, all."""
    return svc.redeem(db, user, code, body)


@router.post("/{code}/sip", response_model=SipOut, status_code=201)
def create_sip(code: int, body: SipIn, user: User = Depends(require_kyc), db: Session = Depends(get_db)):
    """Start a SIP. MONTHLY: day 1-28. WEEKLY: day 1 (Mon) to 7 (Sun)."""
    return sip_service.create(db, user, code, body)
