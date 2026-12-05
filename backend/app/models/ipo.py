from datetime import date
from typing import Optional
from sqlalchemy import BigInteger, CheckConstraint, Date, Float, ForeignKey, Index, String, Text, UniqueConstraint, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from datetime import datetime
from .base import Base, IdMixin, TimestampMixin, enum_type, utcnow
from .enums import IpoStatus, IpoAppStatus


class Ipo(Base, IdMixin, TimestampMixin):
    __tablename__ = "ipos"
    __table_args__ = (CheckConstraint("price_min_paise <= price_max_paise", name="band_valid"),
                      Index("ix_ipos_status_open", "status", "open_date"))
    name: Mapped[str] = mapped_column(String(160))
    symbol: Mapped[Optional[str]] = mapped_column(String(40), unique=True)
    sector_id: Mapped[Optional[int]] = mapped_column(ForeignKey("sectors.id"))
    about: Mapped[Optional[str]] = mapped_column(Text)
    price_min_paise: Mapped[int] = mapped_column(BigInteger)
    price_max_paise: Mapped[int] = mapped_column(BigInteger)
    lot_size: Mapped[int]
    issue_size_paise: Mapped[int] = mapped_column(BigInteger)
    open_date: Mapped[date] = mapped_column(Date)
    close_date: Mapped[date] = mapped_column(Date)
    allotment_date: Mapped[date] = mapped_column(Date)
    listing_date: Mapped[date] = mapped_column(Date)
    listing_price_paise: Mapped[Optional[int]] = mapped_column(BigInteger)
    subscription_x: Mapped[float] = mapped_column(Float, default=0)
    status: Mapped[IpoStatus] = mapped_column(enum_type(IpoStatus), default=IpoStatus.UPCOMING)


class IpoApplication(Base, IdMixin, TimestampMixin):
    __tablename__ = "ipo_applications"
    __table_args__ = (UniqueConstraint("user_id", "ipo_id", name="uq_ipo_app_user"),
                      CheckConstraint("lots > 0", name="lots_positive"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    ipo_id: Mapped[int] = mapped_column(ForeignKey("ipos.id"), index=True)
    lots: Mapped[int]
    bid_price_paise: Mapped[int] = mapped_column(BigInteger)
    blocked_paise: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[IpoAppStatus] = mapped_column(enum_type(IpoAppStatus), default=IpoAppStatus.APPLIED)
    allotted_qty: Mapped[int] = mapped_column(default=0)
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
