from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base, IdMixin, TimestampMixin, enum_type, utcnow
from .enums import MfCategory, MfPlan, MfOption, MfOrderKind, MfOrderStatus, SipFrequency, SipStatus

NAV = Numeric(12, 4)
UNITS = Numeric(18, 4)


class MfScheme(Base, TimestampMixin):
    __tablename__ = "mf_schemes"
    scheme_code: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)   # AMFI code
    name: Mapped[str] = mapped_column(String(255), index=True)
    amc: Mapped[Optional[str]] = mapped_column(String(120))
    category: Mapped[MfCategory] = mapped_column(enum_type(MfCategory))
    plan: Mapped[MfPlan] = mapped_column(enum_type(MfPlan), default=MfPlan.DIRECT)
    option: Mapped[MfOption] = mapped_column(enum_type(MfOption), default=MfOption.GROWTH)
    isin: Mapped[Optional[str]] = mapped_column(String(12))
    risk_level: Mapped[Optional[str]] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(default=True)


class MfNav(Base):
    __tablename__ = "mf_nav"
    scheme_code: Mapped[int] = mapped_column(ForeignKey("mf_schemes.scheme_code", ondelete="CASCADE"), primary_key=True)
    nav_date: Mapped[date] = mapped_column(Date, primary_key=True)
    nav: Mapped[Decimal] = mapped_column(NAV)


class MfSip(Base, IdMixin, TimestampMixin):
    __tablename__ = "mf_sips"
    __table_args__ = (CheckConstraint("amount_paise > 0", name="amount_positive"),
                      CheckConstraint("day_of_month BETWEEN 1 AND 28", name="day_valid"),
                      Index("ix_sips_due", "status", "next_run_date"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    scheme_code: Mapped[int] = mapped_column(ForeignKey("mf_schemes.scheme_code"))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    frequency: Mapped[SipFrequency] = mapped_column(enum_type(SipFrequency), default=SipFrequency.MONTHLY)
    day_of_month: Mapped[int] = mapped_column(default=1)
    next_run_date: Mapped[date] = mapped_column(Date)
    status: Mapped[SipStatus] = mapped_column(enum_type(SipStatus), default=SipStatus.ACTIVE)


class MfOrder(Base, IdMixin, TimestampMixin):
    __tablename__ = "mf_orders"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    scheme_code: Mapped[int] = mapped_column(ForeignKey("mf_schemes.scheme_code"))
    sip_id: Mapped[Optional[int]] = mapped_column(ForeignKey("mf_sips.id"))
    kind: Mapped[MfOrderKind] = mapped_column(enum_type(MfOrderKind))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    units: Mapped[Optional[Decimal]] = mapped_column(UNITS)
    nav_used: Mapped[Optional[Decimal]] = mapped_column(NAV)
    status: Mapped[MfOrderStatus] = mapped_column(enum_type(MfOrderStatus), default=MfOrderStatus.PENDING)
    placed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MfHolding(Base, TimestampMixin):
    __tablename__ = "mf_holdings"
    __table_args__ = (CheckConstraint("units >= 0", name="units_non_negative"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    scheme_code: Mapped[int] = mapped_column(ForeignKey("mf_schemes.scheme_code"), primary_key=True)
    units: Mapped[Decimal] = mapped_column(UNITS)
    avg_nav: Mapped[Decimal] = mapped_column(NAV)
    invested_paise: Mapped[int] = mapped_column(BigInteger)
