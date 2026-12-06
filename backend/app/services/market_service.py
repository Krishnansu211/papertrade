from collections import defaultdict
from typing import List
from sqlalchemy.orm import Session
from app.core.market_hours import market_status
from app.models.enums import InstrumentType
from app.repositories import market_repo
from app.schemas.instrument import InstrumentOut
from app.schemas.market import BreadthOut, MarketStatusOut, OverviewOut, SectorOut, SectorStock
from .instrument_service import quote_out, to_out

INDEX_ORDER = ["NIFTY50", "SENSEX", "BANKNIFTY"]


def status() -> MarketStatusOut:
    return MarketStatusOut(**market_status())


def indices(db: Session) -> List[InstrumentOut]:
    rows = market_repo.rows_of_type(db, InstrumentType.INDEX)
    rows.sort(key=lambda r: INDEX_ORDER.index(r[0].symbol) if r[0].symbol in INDEX_ORDER else 99)
    return [to_out(*r) for r in rows]


def _pct(snap) -> float:
    return (snap.ltp_paise - snap.prev_close_paise) / snap.prev_close_paise * 100 if snap.prev_close_paise else 0.0


def movers(db: Session, kind: str, typ: InstrumentType = InstrumentType.STOCK, limit: int = 5) -> List[InstrumentOut]:
    """gainers: only stocks that are up. losers: only stocks that are down. active: highest volume first."""
    rows = market_repo.rows_of_type(db, typ)
    if kind == "gainers": rows = sorted([r for r in rows if _pct(r[1]) > 0], key=lambda r: -_pct(r[1]))
    elif kind == "losers": rows = sorted([r for r in rows if _pct(r[1]) < 0], key=lambda r: _pct(r[1]))
    else: rows = sorted(rows, key=lambda r: -(r[1].volume or 0))
    return [to_out(*r) for r in rows[:limit]]


def sectors(db: Session) -> List[SectorOut]:
    groups = defaultdict(list)
    for ins, snap, sector in market_repo.rows_of_type(db, InstrumentType.STOCK):
        if sector: groups[sector].append((ins.symbol, _pct(snap)))
    out = []
    for name, items in groups.items():
        items.sort(key=lambda x: -x[1])
        out.append(SectorOut(sector=name, stocks_count=len(items), avg_change_pct=round(sum(p for _, p in items) / len(items), 2),
                             advancers=sum(p > 0 for _, p in items), decliners=sum(p < 0 for _, p in items),
                             top=[SectorStock(symbol=s, change_pct=round(p, 2)) for s, p in items[:3]]))
    return sorted(out, key=lambda s: -s.avg_change_pct)


def breadth(db: Session) -> BreadthOut:
    pcts = [round(_pct(s), 4) for _, s, _ in market_repo.rows_of_type(db, InstrumentType.STOCK)]
    return BreadthOut(advancers=sum(p > 0 for p in pcts), decliners=sum(p < 0 for p in pcts), unchanged=sum(p == 0 for p in pcts))


def overview(db: Session) -> OverviewOut:
    """Everything the landing page needs in one call."""
    return OverviewOut(status=status(), indices=indices(db), gainers=movers(db, "gainers"), losers=movers(db, "losers"),
                       active=movers(db, "active"), sectors=sectors(db), breadth=breadth(db))
