from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.db import get_db
from app.models import User
from app.schemas.portfolio import HoldingsOut, SummaryOut
from app.services import portfolio_service as svc

router = APIRouter(prefix="/portfolio", tags=["Portfolio"])


@router.get("/holdings", response_model=HoldingsOut)
def holdings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Your shares with average price, current value and unrealised P&L."""
    return svc.holdings(db, user.id)


@router.get("/summary", response_model=SummaryOut)
def summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.summary(db, user.id)
