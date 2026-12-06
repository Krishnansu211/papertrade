from typing import List, Optional
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session
from app.models import Instrument, MfScheme, PriceSnapshot, Sector
from app.models.enums import InstrumentType

_CHANGE = (PriceSnapshot.ltp_paise - PriceSnapshot.prev_close_paise) * 1.0 / func.nullif(PriceSnapshot.prev_close_paise, 0)
SORTS = {"symbol": Instrument.symbol.asc(), "price": PriceSnapshot.ltp_paise.desc(),
         "change_desc": _CHANGE.desc(), "change_asc": _CHANGE.asc()}
TRADABLE_TYPES = (InstrumentType.STOCK, InstrumentType.ETF, InstrumentType.INDEX)


def _like(q: str) -> str:
    return q.replace("\\", "").replace("%", "").replace("_", "")


def list_instruments(db: Session, types: Optional[List[InstrumentType]], sector: Optional[str], q: Optional[str],
                     sort: str, limit: int, offset: int):
    base = (select(Instrument, PriceSnapshot, Sector.name).outerjoin(PriceSnapshot, PriceSnapshot.instrument_id == Instrument.id)
            .outerjoin(Sector, Sector.id == Instrument.sector_id)
            .where(Instrument.is_active.is_(True), Instrument.type.in_(types or TRADABLE_TYPES)))
    if sector: base = base.where(func.lower(Sector.name) == sector.lower())
    if q: base = base.where(Instrument.symbol.ilike(f"%{_like(q)}%") | Instrument.name.ilike(f"%{_like(q)}%"))
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    rows = db.execute(base.order_by(SORTS[sort], Instrument.symbol).limit(limit).offset(offset)).all()
    return total, rows


def by_symbol(db: Session, symbol: str):
    return db.execute(select(Instrument, PriceSnapshot, Sector.name).outerjoin(PriceSnapshot, PriceSnapshot.instrument_id == Instrument.id)
                      .outerjoin(Sector, Sector.id == Instrument.sector_id)
                      .where(Instrument.symbol == symbol.upper(), Instrument.is_active.is_(True),
                             Instrument.type.in_(TRADABLE_TYPES))).first()


def search(db: Session, q: str, limit: int):
    q = _like(q.strip())
    if not q: return [], []                      # nothing left after removing wildcard characters
    rank = case((Instrument.symbol.ilike(f"{q}"), 0), (Instrument.symbol.ilike(f"{q}%"), 1),
                (Instrument.name.ilike(f"{q}%"), 2), else_=3)
    ins = db.execute(select(Instrument.type, Instrument.symbol, Instrument.name)
                     .where(Instrument.is_active.is_(True), Instrument.type.in_(TRADABLE_TYPES),
                            Instrument.symbol.ilike(f"%{q}%") | Instrument.name.ilike(f"%{q}%"))
                     .order_by(rank, Instrument.symbol).limit(limit)).all()
    mfs = db.execute(select(MfScheme.scheme_code, MfScheme.name).where(MfScheme.is_active.is_(True), MfScheme.name.ilike(f"%{q}%"))
                     .order_by(MfScheme.name).limit(max(2, limit // 3))).all()
    return ins, mfs
