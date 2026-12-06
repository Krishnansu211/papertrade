from typing import List, Literal
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.core.db import get_db
from app.models.enums import InstrumentType
from app.schemas.instrument import InstrumentOut
from app.schemas.market import BreadthOut, MarketStatusOut, OverviewOut, SectorOut
from app.services import market_service as svc

router = APIRouter(prefix="/market", tags=["Market"])        # public: the landing page needs no login


@router.get("/status", response_model=MarketStatusOut)
def market_status():
    """Open, pre-open or closed (IST, Mon-Fri 9:15 to 15:30). Exchange holidays are not included."""
    return svc.status()


@router.get("/indices", response_model=List[InstrumentOut])
def indices(db: Session = Depends(get_db)):
    """Nifty 50, Sensex and Bank Nifty, for the top strip."""
    return svc.indices(db)


@router.get("/movers", response_model=List[InstrumentOut])
def movers(kind: Literal["gainers", "losers", "active"] = "gainers", type: Literal["STOCK", "ETF"] = "STOCK",
           limit: int = Query(5, ge=1, le=20), db: Session = Depends(get_db)):
    """Gainers are stocks that are up, losers are stocks that are down (so a flat market returns an empty list)."""
    return svc.movers(db, kind, InstrumentType(type), limit)


@router.get("/sectors", response_model=List[SectorOut])
def sectors(db: Session = Depends(get_db)):
    """Average move per sector, best first. Powers the heatmap and its hover tooltip."""
    return svc.sectors(db)


@router.get("/breadth", response_model=BreadthOut)
def breadth(db: Session = Depends(get_db)):
    return svc.breadth(db)


@router.get("/overview", response_model=OverviewOut)
def overview(db: Session = Depends(get_db)):
    """One call with everything the landing page shows."""
    return svc.overview(db)
