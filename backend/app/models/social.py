from datetime import datetime
from typing import Optional
from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base, IdMixin, TimestampMixin, enum_type, utcnow
from .enums import AlertCondition, AlertStatus


class Watchlist(Base, IdMixin, TimestampMixin):
    __tablename__ = "watchlists"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_watchlist_user_name"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(60), default="My Watchlist")


class WatchlistItem(Base, TimestampMixin):
    __tablename__ = "watchlist_items"
    watchlist_id: Mapped[int] = mapped_column(ForeignKey("watchlists.id", ondelete="CASCADE"), primary_key=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), primary_key=True)


class Alert(Base, IdMixin, TimestampMixin):
    __tablename__ = "alerts"
    __table_args__ = (Index("ix_alerts_active", "status", "instrument_id"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"))
    condition: Mapped[AlertCondition] = mapped_column(enum_type(AlertCondition))
    target_price_paise: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[AlertStatus] = mapped_column(enum_type(AlertStatus), default=AlertStatus.ACTIVE)
    triggered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class Notification(Base, IdMixin, TimestampMixin):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notif_user_unread", "user_id", "read_at"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[Optional[str]] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(30), default="INFO")
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
