from datetime import date, datetime
from typing import Optional
from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base, IdMixin, TimestampMixin, CreatedMixin, enum_type, utcnow
from .enums import Side, OrderType, Product, OrderStatus


class Order(Base, IdMixin, TimestampMixin):
    __tablename__ = "orders"
    __table_args__ = (CheckConstraint("qty > 0", name="qty_positive"),
                      CheckConstraint("filled_qty >= 0 AND filled_qty <= qty", name="filled_within_qty"),
                      UniqueConstraint("user_id", "idempotency_key", name="uq_order_idempotency"),
                      Index("ix_orders_user_status", "user_id", "status"),
                      Index("ix_orders_match", "status", "instrument_id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"))
    side: Mapped[Side] = mapped_column(enum_type(Side))
    order_type: Mapped[OrderType] = mapped_column(enum_type(OrderType))
    product: Mapped[Product] = mapped_column(enum_type(Product), default=Product.DELIVERY)
    qty: Mapped[int]
    limit_price_paise: Mapped[Optional[int]] = mapped_column(BigInteger)
    trigger_price_paise: Mapped[Optional[int]] = mapped_column(BigInteger)
    status: Mapped[OrderStatus] = mapped_column(enum_type(OrderStatus), default=OrderStatus.PENDING)
    filled_qty: Mapped[int] = mapped_column(default=0)
    avg_price_paise: Mapped[Optional[int]] = mapped_column(BigInteger)
    reject_reason: Mapped[Optional[str]] = mapped_column(String(255))
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(64))
    placed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Trade(Base, IdMixin, CreatedMixin):
    __tablename__ = "trades"
    __table_args__ = (CheckConstraint("qty > 0", name="qty_positive"),)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    qty: Mapped[int]
    price_paise: Mapped[int] = mapped_column(BigInteger)
    brokerage_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    stt_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    gst_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    stamp_duty_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    exchange_fee_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Holding(Base, TimestampMixin):
    __tablename__ = "holdings"
    __table_args__ = (CheckConstraint("qty >= 0", name="qty_non_negative"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), primary_key=True)
    qty: Mapped[int]
    avg_price_paise: Mapped[int] = mapped_column(BigInteger)


class Position(Base, IdMixin, TimestampMixin):
    """Intraday and F&O positions. qty may be negative for futures/short positions (Tier 3)."""
    __tablename__ = "positions"
    __table_args__ = (UniqueConstraint("user_id", "instrument_id", "product", "trade_date", name="uq_position_day"),
                      Index("ix_positions_user_date", "user_id", "trade_date"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"))
    product: Mapped[Product] = mapped_column(enum_type(Product))
    qty: Mapped[int]
    avg_price_paise: Mapped[int] = mapped_column(BigInteger)
    realized_pnl_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    trade_date: Mapped[date] = mapped_column(Date)
    margin_blocked_paise: Mapped[int] = mapped_column(BigInteger, default=0)
