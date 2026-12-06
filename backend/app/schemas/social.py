from datetime import datetime
from decimal import Decimal
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator
from .instrument import InstrumentOut


class WatchlistIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v: raise ValueError("Name cannot be empty")
        return v


class WatchlistOut(BaseModel):
    id: int
    name: str
    items_count: int


class WatchlistItemsOut(BaseModel):
    watchlist: WatchlistOut
    items: List[InstrumentOut]


class AlertIn(BaseModel):
    symbol: str = Field(min_length=1, max_length=40)
    condition: Literal["ABOVE", "BELOW"]
    target_price: Decimal = Field(gt=0, le=10_000_000, decimal_places=2, description="Rupees")


class AlertOut(BaseModel):
    id: int
    symbol: str
    name: str
    condition: str
    target_price_paise: int
    current_price_paise: int
    status: str                      # ACTIVE, TRIGGERED, CANCELLED
    triggered_at: Optional[datetime]
    created_at: datetime


class NotificationOut(BaseModel):
    id: int
    title: str
    body: Optional[str]
    kind: str                        # ORDER, ALERT, INFO
    read: bool
    created_at: datetime


class NotificationPage(BaseModel):
    total: int
    unread: int
    limit: int
    offset: int
    items: List[NotificationOut]
