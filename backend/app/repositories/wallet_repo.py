from typing import Optional
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import Account, WalletLedger
from app.models.enums import LedgerType


def balances(db: Session, user_id: int) -> tuple[int, int]:
    """Reads fresh values from the database (never a cached ORM object)."""
    row = db.execute(select(Account.cash_paise, Account.blocked_paise).where(Account.user_id == user_id)).one()
    return row.cash_paise, row.blocked_paise


def ledger_page(db: Session, user_id: int, limit: int, offset: int, entry_type: Optional[LedgerType]):
    q = select(WalletLedger).where(WalletLedger.user_id == user_id)
    if entry_type: q = q.where(WalletLedger.entry_type == entry_type)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(WalletLedger.id.desc()).limit(limit).offset(offset)).all()
    return total, rows
