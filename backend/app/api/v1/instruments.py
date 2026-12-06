from typing import List, Literal, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.core.db import get_db
from app.models.enums import InstrumentType
from app.schemas.instrument import CandlesOut, InstrumentOut, InstrumentPage, SearchHit
from app.services import instrument_service as svc

router = APIRouter(prefix="/instruments", tags=["Instruments"])      # public: no login needed


@router.get("", response_model=InstrumentPage)
def list_instruments(type: Optional[List[InstrumentType]] = Query(None, description="STOCK, ETF, INDEX (repeatable)"),
                     sector: Optional[str] = None, q: Optional[str] = Query(None, max_length=40),
                     sort: Literal["symbol", "price", "change_desc", "change_asc"] = "symbol",
                     limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    """Stocks, ETFs and indices with their latest price. sort=change_desc gives top gainers."""
    return svc.list_page(db, type, sector, q, sort, limit, offset)


@router.get("/search", response_model=List[SearchHit])
def search(q: str = Query(min_length=1, max_length=40), limit: int = Query(8, ge=1, le=20), db: Session = Depends(get_db)):
    """Navbar search: matches stocks, ETFs, indices and mutual funds. Exact symbol first."""
    return svc.search(db, q, limit)


@router.get("/{symbol}", response_model=InstrumentOut)
def get_instrument(symbol: str, db: Session = Depends(get_db)):
    return svc.get_one(db, symbol)


@router.get("/{symbol}/candles", response_model=CandlesOut)
def get_candles(symbol: str, interval: str = "1d", days: int = Query(90, ge=5, le=250), db: Session = Depends(get_db)):
    """Daily candles for charts. Generated and cached on first request."""
    return svc.candles(db, symbol, interval, days)
