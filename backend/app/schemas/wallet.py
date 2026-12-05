from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, Field


class AmountIn(BaseModel):
    amount: Decimal = Field(gt=0, le=10_000_000, decimal_places=2, description="In rupees, e.g. 5000.50")


class BalanceOut(BaseModel):
    cash_paise: int
    blocked_paise: int
    total_paise: int
    cash_rupees: str
    blocked_rupees: str


class LedgerEntryOut(BaseModel):
    id: int
    entry_type: str
    amount_paise: int
    amount_rupees: str
    balance_after_paise: int
    balance_after_rupees: str
    ref_type: Optional[str]
    ref_id: Optional[int]
    note: Optional[str]
    created_at: datetime


class LedgerPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[LedgerEntryOut]
