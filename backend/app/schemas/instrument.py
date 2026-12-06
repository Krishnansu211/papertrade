from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel


class QuoteOut(BaseModel):
    ltp: str
    ltp_paise: int
    prev_close_paise: int
    change_paise: int
    change_pct: float
    open_paise: Optional[int]
    high_paise: Optional[int]
    low_paise: Optional[int]
    volume: Optional[int]
    source: str                      # LIVE or SIMULATED
    updated_at: datetime


class InstrumentOut(BaseModel):
    symbol: str
    name: str
    type: str
    exchange: str
    sector: Optional[str]
    lot_size: int
    quote: Optional[QuoteOut]


class InstrumentPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[InstrumentOut]


class SearchHit(BaseModel):
    type: str                        # STOCK, ETF, INDEX or MF
    symbol: str                      # for MF this is the scheme code
    name: str


class CandleOut(BaseModel):
    date: str
    open_paise: int
    high_paise: int
    low_paise: int
    close_paise: int
    volume: Optional[int]


class CandlesOut(BaseModel):
    symbol: str
    interval: str
    candles: List[CandleOut]
