from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.money import to_paise
from app.models import Instrument, PriceSnapshot
from app.models.enums import InstrumentType, PriceSource
from app.providers.base import PriceProvider, ProviderItem

IST = timezone(timedelta(hours=5, minutes=30))
TRACKED = (InstrumentType.STOCK, InstrumentType.ETF, InstrumentType.INDEX)
PRICE_STATUS: dict = {"last_run_utc": None, "provider": None, "live": 0, "simulated": 0, "missing": 0, "error": None}


def _p(paise: Optional[int]) -> Optional[float]:
    return None if paise is None else paise / 100


def _paise(x: Optional[float]) -> Optional[int]:
    return None if x is None else to_paise(Decimal(str(round(x, 2))))


def _ist_day(dt: datetime):
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(IST).date()


def refresh_prices(db: Session, provider: PriceProvider) -> dict:
    """Fetch quotes for every tracked instrument and overwrite its snapshot. Safe to call repeatedly."""
    now = datetime.now(timezone.utc)
    rows = db.execute(select(Instrument, PriceSnapshot).join(PriceSnapshot, PriceSnapshot.instrument_id == Instrument.id)
                      .where(Instrument.is_active.is_(True), Instrument.type.in_(TRACKED))).all()
    items = []
    for ins, s in rows:
        it = ProviderItem(ins.symbol, ins.provider_symbol or ins.symbol, _p(s.ltp_paise), _p(s.prev_close_paise),
                          _p(s.open_paise), _p(s.high_paise), _p(s.low_paise), s.volume)
        if s.source == PriceSource.SIMULATED and _ist_day(s.updated_at) != _ist_day(now):   # new trading day for simulated data
            it.prev_close, it.open, it.high, it.low, it.volume = it.ltp, it.ltp, it.ltp, it.ltp, 0
        items.append(it)
    quotes = provider.fetch(items)
    counts = {"live": 0, "simulated": 0, "missing": 0}
    for ins, s in rows:
        q = quotes.get(ins.symbol)
        if not q: counts["missing"] += 1; continue
        s.ltp_paise, s.prev_close_paise = _paise(q.ltp), _paise(q.prev_close)
        s.open_paise, s.high_paise, s.low_paise, s.volume = _paise(q.open), _paise(q.high), _paise(q.low), q.volume
        s.source, s.updated_at = q.source, now
        counts[q.source.value.lower()] += 1
    db.commit()
    PRICE_STATUS.update(last_run_utc=now.isoformat(timespec="seconds"), provider=provider.name, error=None, **counts)
    return counts


def get_ltp_paise(db: Session, instrument_id: int) -> int:
    """Used by the order engine."""
    return db.get(PriceSnapshot, instrument_id).ltp_paise
