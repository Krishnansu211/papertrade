from datetime import datetime
from typing import Optional
from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base, IdMixin, TimestampMixin, enum_type, utcnow
from .enums import InstrumentType, PriceSource


class Sector(Base, IdMixin, TimestampMixin):
    __tablename__ = "sectors"
    name: Mapped[str] = mapped_column(String(80), unique=True)


class Instrument(Base, IdMixin, TimestampMixin):
    """Everything tradable or quotable: stocks, ETFs, indices, futures, options."""
    __tablename__ = "instruments"
    __table_args__ = (UniqueConstraint("symbol", "exchange", "type", name="uq_instrument_symbol"),
                      Index("ix_instruments_type_active", "type", "is_active"))
    symbol: Mapped[str] = mapped_column(String(40), index=True)
    exchange: Mapped[str] = mapped_column(String(10), default="NSE")
    type: Mapped[InstrumentType] = mapped_column(enum_type(InstrumentType))
    name: Mapped[str] = mapped_column(String(160))
    isin: Mapped[Optional[str]] = mapped_column(String(12))
    sector_id: Mapped[Optional[int]] = mapped_column(ForeignKey("sectors.id"), index=True)
    lot_size: Mapped[int] = mapped_column(default=1)
    tick_size_paise: Mapped[int] = mapped_column(default=5)
    provider_symbol: Mapped[Optional[str]] = mapped_column(String(40))   # e.g. RELIANCE.NS for Yahoo
    is_active: Mapped[bool] = mapped_column(default=True)
    sector: Mapped[Optional[Sector]] = relationship()
    snapshot: Mapped[Optional["PriceSnapshot"]] = relationship(back_populates="instrument", uselist=False)


class InstrumentDetail(Base, TimestampMixin):
    __tablename__ = "instrument_details"
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id", ondelete="CASCADE"), primary_key=True)
    about: Mapped[Optional[str]] = mapped_column(Text)
    market_cap_paise: Mapped[Optional[int]] = mapped_column(BigInteger)
    pe: Mapped[Optional[float]] = mapped_column(Float)
    pb: Mapped[Optional[float]] = mapped_column(Float)
    div_yield: Mapped[Optional[float]] = mapped_column(Float)
    high_52w_paise: Mapped[Optional[int]] = mapped_column(BigInteger)
    low_52w_paise: Mapped[Optional[int]] = mapped_column(BigInteger)


class PriceSnapshot(Base):
    """Latest price, one row per instrument. Overwritten by the price job."""
    __tablename__ = "price_snapshots"
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id", ondelete="CASCADE"), primary_key=True)
    ltp_paise: Mapped[int] = mapped_column(BigInteger)
    prev_close_paise: Mapped[int] = mapped_column(BigInteger)
    open_paise: Mapped[Optional[int]] = mapped_column(BigInteger)
    high_paise: Mapped[Optional[int]] = mapped_column(BigInteger)
    low_paise: Mapped[Optional[int]] = mapped_column(BigInteger)
    volume: Mapped[Optional[int]] = mapped_column(BigInteger)
    source: Mapped[PriceSource] = mapped_column(enum_type(PriceSource), default=PriceSource.SIMULATED)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    instrument: Mapped[Instrument] = relationship(back_populates="snapshot")


class PriceCandle(Base):
    __tablename__ = "price_candles"
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id", ondelete="CASCADE"), primary_key=True)
    interval: Mapped[str] = mapped_column(String(5), primary_key=True)     # 1d, 1h, 5m
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    open_paise: Mapped[int] = mapped_column(BigInteger)
    high_paise: Mapped[int] = mapped_column(BigInteger)
    low_paise: Mapped[int] = mapped_column(BigInteger)
    close_paise: Mapped[int] = mapped_column(BigInteger)
    volume: Mapped[Optional[int]] = mapped_column(BigInteger)


class IndexConstituent(Base, TimestampMixin):
    __tablename__ = "index_constituents"
    index_id: Mapped[int] = mapped_column(ForeignKey("instruments.id", ondelete="CASCADE"), primary_key=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id", ondelete="CASCADE"), primary_key=True, index=True)
    weight: Mapped[Optional[float]] = mapped_column(Float)
