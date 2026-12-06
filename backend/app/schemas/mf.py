from datetime import date, datetime
from decimal import Decimal
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, model_validator

Rupees = Decimal


class SchemeOut(BaseModel):
    scheme_code: int
    name: str
    amc: Optional[str]
    category: str
    plan: str
    option: str
    risk_level: Optional[str]
    nav: Optional[Decimal]
    nav_date: Optional[date]
    change_pct: Optional[float]            # vs the previous NAV


class SchemeDetailOut(SchemeOut):
    returns_pct: dict                      # {"1m": .., "3m": .., "6m": .., "1y": ..}; null when history is too short
    nav_source: str


class SchemePage(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[SchemeOut]


class NavPoint(BaseModel):
    date: date
    nav: Decimal


class BuyIn(BaseModel):
    amount: Decimal = Field(ge=100, le=10_000_000, decimal_places=2, description="Rupees. Minimum 100.")


class RedeemIn(BaseModel):
    units: Optional[Decimal] = Field(default=None, gt=0, decimal_places=4)
    amount: Optional[Decimal] = Field(default=None, gt=0, decimal_places=2, description="Rupees to receive")
    all: bool = False

    @model_validator(mode="after")
    def _exactly_one(self):
        if sum([self.units is not None, self.amount is not None, self.all]) != 1:
            raise ValueError("Send exactly one of: units, amount, all")
        return self


class MfOrderOut(BaseModel):
    id: int
    scheme_code: int
    scheme_name: str
    kind: str                              # LUMPSUM, SIP, REDEEM
    amount_paise: int
    units: Optional[Decimal]
    nav_used: Optional[Decimal]
    status: str
    sip_id: Optional[int]
    placed_at: datetime


class MfOrderPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[MfOrderOut]


class MfHoldingOut(BaseModel):
    scheme_code: int
    name: str
    category: str
    units: Decimal
    avg_nav: Decimal
    nav: Decimal
    nav_date: date
    invested_paise: int
    current_paise: int
    pnl_paise: int
    pnl_pct: float


class MfHoldingsOut(BaseModel):
    items: List[MfHoldingOut]
    invested_paise: int
    current_paise: int
    pnl_paise: int
    pnl_pct: float


class SipIn(BaseModel):
    amount: Decimal = Field(ge=100, le=1_000_000, decimal_places=2, description="Rupees per installment. Minimum 100.")
    frequency: Literal["MONTHLY", "WEEKLY"] = "MONTHLY"
    day: int = Field(ge=1, le=28, description="MONTHLY: day of month (1-28). WEEKLY: weekday 1=Mon ... 7=Sun")

    @model_validator(mode="after")
    def _weekday_range(self):
        if self.frequency == "WEEKLY" and self.day > 7: raise ValueError("For WEEKLY, day must be 1 (Mon) to 7 (Sun)")
        return self


class SipPatch(BaseModel):
    status: Literal["ACTIVE", "PAUSED"]


class SipOut(BaseModel):
    id: int
    scheme_code: int
    scheme_name: str
    amount_paise: int
    frequency: str
    day: int
    next_run_date: date
    status: str
