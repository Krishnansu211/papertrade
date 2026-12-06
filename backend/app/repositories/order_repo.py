from typing import Optional
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import Holding, Instrument, Order, PriceSnapshot, Trade
from app.models.enums import OrderStatus, Side

_BASE = (select(Order, Instrument.symbol, Instrument.name, Trade).join(Instrument, Instrument.id == Order.instrument_id)
         .outerjoin(Trade, Trade.order_id == Order.id))


def get_row(db: Session, order_id: int, user_id: int):
    return db.execute(_BASE.where(Order.id == order_id, Order.user_id == user_id)).first()


def by_idempotency(db: Session, user_id: int, key: str) -> Optional[Order]:
    return db.scalar(select(Order).where(Order.user_id == user_id, Order.idempotency_key == key))


def list_rows(db: Session, user_id: int, status: Optional[OrderStatus], limit: int, offset: int):
    q = _BASE.where(Order.user_id == user_id)
    if status: q = q.where(Order.status == status)
    total = db.scalar(select(func.count()).select_from(q.with_only_columns(Order.id).subquery()))
    return total, db.execute(q.order_by(Order.id.desc()).limit(limit).offset(offset)).all()


def pending_sell_qty(db: Session, user_id: int, instrument_id: int) -> int:
    return db.scalar(select(func.coalesce(func.sum(Order.qty), 0)).where(
        Order.user_id == user_id, Order.instrument_id == instrument_id, Order.side == Side.SELL, Order.status == OrderStatus.PENDING))


def pending_orders(db: Session):
    return db.scalars(select(Order).where(Order.status == OrderStatus.PENDING).order_by(Order.id)).all()


def holding(db: Session, user_id: int, instrument_id: int) -> Optional[Holding]:
    return db.get(Holding, (user_id, instrument_id))


def holding_rows(db: Session, user_id: int):
    return db.execute(select(Holding, Instrument.symbol, Instrument.name, PriceSnapshot)
                      .join(Instrument, Instrument.id == Holding.instrument_id)
                      .join(PriceSnapshot, PriceSnapshot.instrument_id == Holding.instrument_id)
                      .where(Holding.user_id == user_id, Holding.qty > 0).order_by(Instrument.symbol)).all()
