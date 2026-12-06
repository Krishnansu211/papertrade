from datetime import datetime
from decimal import Decimal
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, model_validator


class OrderIn(BaseModel):
    symbol: str = Field(min_length=1, max_length=40)
    side: Literal["BUY", "SELL"]
    order_type: Literal["MARKET", "LIMIT"] = "MARKET"
    qty: int = Field(gt=0, le=100_000)
    limit_price: Optional[Decimal] = Field(default=None, gt=0, le=10_000_000, decimal_places=2, description="Rupees. Required for LIMIT.")

    @model_validator(mode="after")
    def _limit_rules(self):
        if self.order_type == "LIMIT" and self.limit_price is None: raise ValueError("limit_price is required for LIMIT orders")
        if self.order_type == "MARKET": self.limit_price = None
        return self


class ChargesOut(BaseModel):
    brokerage_paise: int
    stt_paise: int
    exchange_fee_paise: int
    gst_paise: int
    stamp_duty_paise: int
    total_paise: int


class OrderOut(BaseModel):
    id: int
    symbol: str
    name: str
    side: str
    order_type: str
    product: str
    qty: int
    filled_qty: int
    limit_price_paise: Optional[int]
    avg_price_paise: Optional[int]
    value_paise: Optional[int]               # price x qty once executed
    status: str                              # PENDING, EXECUTED, CANCELLED, REJECTED
    reject_reason: Optional[str]
    charges: Optional[ChargesOut]
    placed_at: datetime


class OrderPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[OrderOut]


class EstimateOut(BaseModel):
    symbol: str
    side: str
    qty: int
    price_paise: int
    value_paise: int
    charges: ChargesOut
    total_paise: int                         # BUY: value + charges (cash needed). SELL: value - charges (cash received)
