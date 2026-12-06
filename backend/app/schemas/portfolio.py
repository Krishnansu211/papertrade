from typing import List
from pydantic import BaseModel


class HoldingOut(BaseModel):
    symbol: str
    name: str
    qty: int
    avg_price_paise: int
    ltp_paise: int
    invested_paise: int
    current_paise: int
    pnl_paise: int
    pnl_pct: float
    day_change_paise: int


class HoldingsOut(BaseModel):
    items: List[HoldingOut]


class SummaryOut(BaseModel):
    cash_paise: int
    blocked_paise: int
    invested_paise: int
    current_paise: int
    pnl_paise: int
    pnl_pct: float
    day_pnl_paise: int
    total_value_paise: int                   # cash + blocked + current value of holdings
    holdings_count: int
