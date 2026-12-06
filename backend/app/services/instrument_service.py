from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.errors import AppError
from app.core.money import fmt_rupees, to_paise
from app.models import Instrument, PriceCandle, PriceSnapshot
from app.providers import get_provider
from app.providers.base import ProviderItem
from app.repositories import instrument_repo
from app.schemas.instrument import (CandleOut, CandlesOut, InstrumentOut, InstrumentPage, QuoteOut, SearchHit)


def quote_out(s: Optional[PriceSnapshot]) -> Optional[QuoteOut]:
    if s is None: return None
    change = s.ltp_paise - s.prev_close_paise
    pct = round(change / s.prev_close_paise * 100, 2) if s.prev_close_paise else 0.0
    return QuoteOut(ltp=fmt_rupees(s.ltp_paise), ltp_paise=s.ltp_paise, prev_close_paise=s.prev_close_paise, change_paise=change,
                    change_pct=pct, open_paise=s.open_paise, high_paise=s.high_paise, low_paise=s.low_paise,
                    volume=s.volume, source=s.source.value, updated_at=s.updated_at)


def to_out(ins: Instrument, snap, sector: Optional[str]) -> InstrumentOut:
    return InstrumentOut(symbol=ins.symbol, name=ins.name, type=ins.type.value, exchange=ins.exchange, sector=sector,
                         lot_size=ins.lot_size, quote=quote_out(snap))


def list_page(db, types, sector, q, sort, limit, offset) -> InstrumentPage:
    total, rows = instrument_repo.list_instruments(db, types, sector, q, sort, limit, offset)
    return InstrumentPage(total=total, limit=limit, offset=offset, items=[to_out(i, s, sec) for i, s, sec in rows])


def get_one(db: Session, symbol: str) -> InstrumentOut:
    row = instrument_repo.by_symbol(db, symbol)
    if not row: raise AppError(404, "INSTRUMENT_NOT_FOUND", f"No instrument with symbol '{symbol.upper()}'.")
    return to_out(*row)


def search(db: Session, q: str, limit: int):
    ins, mfs = instrument_repo.search(db, q, limit)
    return [SearchHit(type=t.value, symbol=s, name=n) for t, s, n in ins] + [SearchHit(type="MF", symbol=str(c), name=n) for c, n in mfs]
def candles(db: Session, symbol: str, interval: str, days: int) -> CandlesOut:
    """Last `days` trading-day candles. Counts candles, not calendar days, so market holidays do not shorten the result."""
    if interval != "1d": raise AppError(400, "INTERVAL_NOT_SUPPORTED", "Only interval=1d is supported for now.")
    row = instrument_repo.by_symbol(db, symbol)
    if not row: raise AppError(404, "INSTRUMENT_NOT_FOUND", f"No instrument with symbol '{symbol.upper()}'.")
    ins, snap, _ = row
    base = select(PriceCandle).where(PriceCandle.instrument_id == ins.id, PriceCandle.interval == interval)
    latest = lambda: db.scalars(base.order_by(PriceCandle.ts.desc()).limit(days)).all()
    rows = latest()
    if len(rows) < min(days, 200):                      # not cached yet: backfill about one year from the provider
        have = {t.date() for t in db.scalars(select(PriceCandle.ts).where(
            PriceCandle.instrument_id == ins.id, PriceCandle.interval == interval)).all()}
        item = ProviderItem(ins.symbol, ins.provider_symbol or ins.symbol, snap.ltp_paise / 100, snap.prev_close_paise / 100)
        for c in get_provider().history(item, 250):
            if c.day in have: continue
            db.add(PriceCandle(instrument_id=ins.id, interval=interval, ts=datetime(c.day.year, c.day.month, c.day.day, tzinfo=timezone.utc),
                               open_paise=to_paise(Decimal(str(c.open))), high_paise=to_paise(Decimal(str(c.high))),
                               low_paise=to_paise(Decimal(str(c.low))), close_paise=to_paise(Decimal(str(c.close))), volume=c.volume))
        db.commit()
        rows = latest()
    rows = sorted(rows, key=lambda r: r.ts)
    return CandlesOut(symbol=ins.symbol, interval=interval, candles=[
        CandleOut(date=str(r.ts.date()), open_paise=r.open_paise, high_paise=r.high_paise, low_paise=r.low_paise,
                  close_paise=r.close_paise, volume=r.volume) for r in rows])