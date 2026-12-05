from datetime import date, datetime
from typing import Optional
from sqlalchemy import BigInteger, Date, DateTime, Float, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base, IdMixin, TimestampMixin, enum_type, utcnow
from .enums import FnoKind


class FnoContract(Base, IdMixin, TimestampMixin):
    __tablename__ = "fno_contracts"
    __table_args__ = (UniqueConstraint("underlying_id", "kind", "expiry_date", "strike_paise", name="uq_fno_contract"),)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), unique=True)   # the contract itself
    underlying_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), index=True)
    kind: Mapped[FnoKind] = mapped_column(enum_type(FnoKind))
    expiry_date: Mapped[date] = mapped_column(Date, index=True)
    strike_paise: Mapped[Optional[int]] = mapped_column(BigInteger)       # NULL for futures
    lot_size: Mapped[int]


class FnoQuote(Base):
    """Black-Scholes computed values (simulated, not exchange data)."""
    __tablename__ = "fno_quotes"
    contract_id: Mapped[int] = mapped_column(ForeignKey("fno_contracts.id", ondelete="CASCADE"), primary_key=True)
    ltp_paise: Mapped[int] = mapped_column(BigInteger)
    iv: Mapped[Optional[float]] = mapped_column(Float)
    delta: Mapped[Optional[float]] = mapped_column(Float)
    gamma: Mapped[Optional[float]] = mapped_column(Float)
    theta: Mapped[Optional[float]] = mapped_column(Float)
    vega: Mapped[Optional[float]] = mapped_column(Float)
    oi_simulated: Mapped[Optional[int]] = mapped_column(BigInteger)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
