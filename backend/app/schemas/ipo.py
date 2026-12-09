from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class IpoOut(BaseModel):
    id: int
    name: str
    symbol: Optional[str]
    sector: Optional[str]
    about: Optional[str]
    price_min_paise: int
    price_max_paise: int
    lot_size: int
    min_investment_paise: int            # one lot at the upper price
    max_lots: int                        # retail limit: Rs 2,00,000 per application
    issue_size_paise: int
    open_date: date
    close_date: date
    allotment_date: date
    listing_date: date
    subscription_x: float
    status: str                          # UPCOMING, OPEN, CLOSED, ALLOTTED, LISTED
    listing_price_paise: Optional[int]
    listing_gain_pct: Optional[float]


class IpoPage(BaseModel):
    total: int
    items: List[IpoOut]


class ApplyIn(BaseModel):
    lots: int = Field(gt=0, le=1000, description="Number of lots. Applications are at the cut-off (upper) price.")


class ApplicationOut(BaseModel):
    id: int
    ipo_id: int
    ipo_name: str
    symbol: Optional[str]
    ipo_status: str
    lots: int
    lot_size: int
    price_paise: int                     # the price you bid at (upper band)
    blocked_paise: int                   # money held while the application is active
    status: str                          # APPLIED, ALLOTTED, NOT_ALLOTTED, CANCELLED
    allotted_qty: int
    amount_paid_paise: int               # what was actually charged if allotted
    applied_at: datetime
