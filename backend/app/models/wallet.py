from typing import Optional
from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base, IdMixin, TimestampMixin, CreatedMixin, enum_type
from .enums import LedgerType


class Account(Base, TimestampMixin):
    """Balance snapshot. Source of truth is wallet_ledger; this is kept in sync in the same transaction."""
    __tablename__ = "accounts"
    __table_args__ = (CheckConstraint("cash_paise >= 0", name="cash_non_negative"),
                      CheckConstraint("blocked_paise >= 0", name="blocked_non_negative"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    cash_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    blocked_paise: Mapped[int] = mapped_column(BigInteger, default=0)


class WalletLedger(Base, IdMixin, CreatedMixin):
    """Append-only. Never update or delete rows."""
    __tablename__ = "wallet_ledger"
    __table_args__ = (Index("ix_ledger_user_created", "user_id", "created_at"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    entry_type: Mapped[LedgerType] = mapped_column(enum_type(LedgerType))
    amount_paise: Mapped[int] = mapped_column(BigInteger)          # signed: + credit, - debit
    balance_after_paise: Mapped[int] = mapped_column(BigInteger)
    ref_type: Mapped[Optional[str]] = mapped_column(String(30))    # order, ipo_application, mf_order ...
    ref_id: Mapped[Optional[int]]
    note: Mapped[Optional[str]] = mapped_column(String(255))
