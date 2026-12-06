from typing import Optional
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import Alert, Instrument, Notification, PriceSnapshot, Sector, Watchlist, WatchlistItem
from app.models.enums import AlertStatus


# ---- watchlists
def watchlists(db: Session, user_id: int):
    return db.execute(select(Watchlist, func.count(WatchlistItem.instrument_id)).outerjoin(
        WatchlistItem, WatchlistItem.watchlist_id == Watchlist.id).where(Watchlist.user_id == user_id)
        .group_by(Watchlist.id).order_by(Watchlist.id)).all()


def watchlist(db: Session, user_id: int, wl_id: int) -> Optional[Watchlist]:
    return db.scalar(select(Watchlist).where(Watchlist.id == wl_id, Watchlist.user_id == user_id))


def first_watchlist(db: Session, user_id: int) -> Optional[Watchlist]:
    return db.scalar(select(Watchlist).where(Watchlist.user_id == user_id).order_by(Watchlist.id).limit(1))


def name_taken(db: Session, user_id: int, name: str, except_id: Optional[int] = None) -> bool:
    q = select(Watchlist.id).where(Watchlist.user_id == user_id, func.lower(Watchlist.name) == name.lower())
    if except_id: q = q.where(Watchlist.id != except_id)
    return db.scalar(q) is not None


def item_count(db: Session, wl_id: int) -> int:
    return db.scalar(select(func.count()).select_from(WatchlistItem).where(WatchlistItem.watchlist_id == wl_id))


def item_exists(db: Session, wl_id: int, instrument_id: int) -> bool:
    return db.get(WatchlistItem, (wl_id, instrument_id)) is not None


def item_rows(db: Session, wl_id: int):
    return db.execute(select(Instrument, PriceSnapshot, Sector.name).join(WatchlistItem, WatchlistItem.instrument_id == Instrument.id)
                      .outerjoin(PriceSnapshot, PriceSnapshot.instrument_id == Instrument.id)
                      .outerjoin(Sector, Sector.id == Instrument.sector_id).where(WatchlistItem.watchlist_id == wl_id)
                      .order_by(WatchlistItem.created_at.desc(), Instrument.symbol)).all()


# ---- alerts
def alert_rows(db: Session, user_id: int, status: Optional[AlertStatus]):
    q = (select(Alert, Instrument.symbol, Instrument.name, PriceSnapshot.ltp_paise)
         .join(Instrument, Instrument.id == Alert.instrument_id).join(PriceSnapshot, PriceSnapshot.instrument_id == Alert.instrument_id)
         .where(Alert.user_id == user_id))
    if status: q = q.where(Alert.status == status)
    return db.execute(q.order_by(Alert.id.desc())).all()


def alert_row(db: Session, user_id: int, alert_id: int):
    return db.execute(select(Alert, Instrument.symbol, Instrument.name, PriceSnapshot.ltp_paise)
                      .join(Instrument, Instrument.id == Alert.instrument_id).join(PriceSnapshot, PriceSnapshot.instrument_id == Alert.instrument_id)
                      .where(Alert.id == alert_id, Alert.user_id == user_id)).first()


def active_alert_count(db: Session, user_id: int) -> int:
    return db.scalar(select(func.count()).select_from(Alert).where(Alert.user_id == user_id, Alert.status == AlertStatus.ACTIVE))


def active_alerts_with_price(db: Session):
    return db.execute(select(Alert, Instrument.symbol, PriceSnapshot.ltp_paise).join(Instrument, Instrument.id == Alert.instrument_id)
                      .join(PriceSnapshot, PriceSnapshot.instrument_id == Alert.instrument_id).where(Alert.status == AlertStatus.ACTIVE)).all()


# ---- notifications
def notification_page(db: Session, user_id: int, unread_only: bool, limit: int, offset: int):
    base = select(Notification).where(Notification.user_id == user_id)
    if unread_only: base = base.where(Notification.read_at.is_(None))
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    unread = db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == user_id, Notification.read_at.is_(None)))
    return total, unread, db.scalars(base.order_by(Notification.id.desc()).limit(limit).offset(offset)).all()
