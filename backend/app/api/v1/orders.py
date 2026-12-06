from decimal import Decimal
from typing import Literal, Optional
from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session
from app.api.deps import require_kyc
from app.core.db import get_db
from app.models import User
from app.models.enums import OrderStatus
from app.schemas.order import EstimateOut, OrderIn, OrderOut, OrderPage
from app.services import order_service as svc

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.get("/estimate", response_model=EstimateOut)
def estimate(symbol: str, side: Literal["BUY", "SELL"], qty: int = Query(gt=0, le=100_000),
             price: Optional[Decimal] = Query(None, gt=0), db: Session = Depends(get_db)):
    """Charges and total cost before you order. Uses the current price unless you pass one. No login needed."""
    return svc.estimate(db, symbol, side, qty, price)


@router.post("", response_model=OrderOut, status_code=201)
def place_order(body: OrderIn, idempotency_key: Optional[str] = Header(None), user: User = Depends(require_kyc),
                db: Session = Depends(get_db)):
    """Market orders fill at once. Limit orders fill when the price allows, otherwise they stay PENDING.
    Send an `Idempotency-Key` header to make retries safe."""
    return svc.place_order(db, user, body, idempotency_key)


@router.get("", response_model=OrderPage)
def list_orders(status: Optional[OrderStatus] = None, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
                user: User = Depends(require_kyc), db: Session = Depends(get_db)):
    return svc.list_orders(db, user, status, limit, offset)


@router.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: int, user: User = Depends(require_kyc), db: Session = Depends(get_db)):
    return svc.get_order(db, user, order_id)


@router.delete("/{order_id}", response_model=OrderOut)
def cancel_order(order_id: int, user: User = Depends(require_kyc), db: Session = Depends(get_db)):
    """Only PENDING orders can be cancelled."""
    return svc.cancel_order(db, user, order_id)
