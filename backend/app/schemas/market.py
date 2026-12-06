from typing import List, Optional
from pydantic import BaseModel
from .instrument import InstrumentOut


class MarketStatusOut(BaseModel):
    open: bool
    session: str                     # OPEN, PRE_OPEN or CLOSED
    now_ist: str
    next_open_ist: Optional[str]
    closes_at_ist: Optional[str]


class SectorStock(BaseModel):
    symbol: str
    change_pct: float


class SectorOut(BaseModel):
    sector: str
    stocks_count: int
    avg_change_pct: float
    advancers: int
    decliners: int
    top: List[SectorStock]           # best three stocks, for the hover tooltip


class BreadthOut(BaseModel):
    advancers: int
    decliners: int
    unchanged: int


class OverviewOut(BaseModel):
    status: MarketStatusOut
    indices: List[InstrumentOut]
    gainers: List[InstrumentOut]
    losers: List[InstrumentOut]
    active: List[InstrumentOut]
    sectors: List[SectorOut]
    breadth: BreadthOut
