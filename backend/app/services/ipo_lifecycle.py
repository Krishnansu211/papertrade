"""IPO life cycle, run by the scheduler every minute:
   UPCOMING -> OPEN (open date) -> CLOSED (after close date) -> ALLOTTED (allotment date) -> LISTED (listing date)

Allotment simulation (all applications are at the cut-off price, which is the upper band):
  * subscription <= 1x  : everyone gets everything they applied for.
  * subscription  > 1x  : a lottery for ONE lot per applicant, with probability 1 / subscription (like real retail allotment).
    The lottery is seeded with (ipo id, application id), so the result is repeatable and cannot change if the job runs twice.
Listing: the company becomes a normal tradable stock and allotted shares appear in holdings.
The listing price is simulated from the demand (subscription) when the IPO has none yet."""
import logging, math, random
from datetime import date
from typing import Optional
from sqlalchemy.orm import Session
from app.models import Holding, Instrument, Ipo, PriceSnapshot
from app.models.enums import InstrumentType, IpoAppStatus, IpoStatus, PriceSource
from app.repositories import ipo_repo
from . import notification_service, wallet_service

log = logging.getLogger("papertrade.ipo")


def next_status(ipo: Ipo, today: date) -> Optional[IpoStatus]:
    if ipo.status == IpoStatus.UPCOMING and today >= ipo.open_date: return IpoStatus.OPEN
    if ipo.status == IpoStatus.OPEN and today > ipo.close_date: return IpoStatus.CLOSED
    if ipo.status == IpoStatus.CLOSED and today >= ipo.allotment_date: return IpoStatus.ALLOTTED
    if ipo.status == IpoStatus.ALLOTTED and today >= ipo.listing_date: return IpoStatus.LISTED
    return None


def lots_allotted(ipo: Ipo, app) -> int:
    s = ipo.subscription_x or 0
    if s <= 1: return app.lots
    return 1 if random.Random(f"{ipo.id}:{app.id}").random() < 1 / s else 0


def allot(db: Session, ipo: Ipo) -> None:
    issue = ipo.price_max_paise
    for app in ipo_repo.open_applications(db, ipo.id):
        lots = min(lots_allotted(ipo, app), app.lots)
        if lots > 0:
            qty = lots * ipo.lot_size
            cost = qty * issue
            wallet_service.consume_blocked(db, app.user_id, cost)                       # the bid money becomes the payment
            if app.blocked_paise > cost:
                wallet_service.release(db, app.user_id, app.blocked_paise - cost, "ipo_application", app.id, f"IPO refund (unallotted part): {ipo.name}")
            app.status, app.allotted_qty = IpoAppStatus.ALLOTTED, qty
            notification_service.notify(db, app.user_id, f"IPO allotted: {ipo.name}",
                                        f"You got {qty} shares at Rs {issue / 100:,.2f}. They appear in your holdings on {ipo.listing_date}.", "IPO")
        else:
            wallet_service.release(db, app.user_id, app.blocked_paise, "ipo_application", app.id, f"IPO refund (not allotted): {ipo.name}")
            app.status = IpoAppStatus.NOT_ALLOTTED
            notification_service.notify(db, app.user_id, f"IPO not allotted: {ipo.name}",
                                        f"Rs {app.blocked_paise / 100:,.2f} has been returned to your cash.", "IPO")


def _simulated_listing_price(ipo: Ipo) -> int:
    rng = random.Random(f"listing:{ipo.id}")
    gain = min(0.5, 0.04 * math.sqrt(max(ipo.subscription_x, 0)) ) + rng.gauss(0, 0.03)
    return max(1, round(ipo.price_max_paise * (1 + max(-0.2, min(0.6, gain)))))


def ensure_instrument(db: Session, ipo: Ipo) -> Instrument:
    symbol = ipo.symbol or f"IPO{ipo.id}"
    ins = ipo_repo.instrument_for(db, symbol)
    if ins: return ins
    price = ipo.listing_price_paise or _simulated_listing_price(ipo)
    ipo.listing_price_paise = price
    ins = Instrument(symbol=symbol, exchange="NSE", type=InstrumentType.STOCK, name=ipo.name, sector_id=ipo.sector_id, provider_symbol=f"{symbol}.NS")
    db.add(ins); db.flush()
    db.add(PriceSnapshot(instrument_id=ins.id, ltp_paise=price, prev_close_paise=ipo.price_max_paise, open_paise=price,
                         high_paise=price, low_paise=price, volume=0, source=PriceSource.SIMULATED))
    return ins


def list_ipo(db: Session, ipo: Ipo) -> None:
    ins = ensure_instrument(db, ipo)
    for app in ipo_repo.allotted_applications(db, ipo.id):
        if db.get(Holding, (app.user_id, ins.id)) is None:                        # never credit twice
            db.add(Holding(user_id=app.user_id, instrument_id=ins.id, qty=app.allotted_qty, avg_price_paise=ipo.price_max_paise))
            notification_service.notify(db, app.user_id, f"{ipo.name} is now listed",
                                        f"{app.allotted_qty} shares added to your holdings. Listing price Rs {ipo.listing_price_paise / 100:,.2f}.", "IPO")


def advance(db: Session, today: Optional[date] = None) -> dict:
    """Moves every IPO as far along as the dates allow. Safe to run repeatedly and after the app was off for days."""
    today = today or date.today()
    stats = {"opened": 0, "closed": 0, "allotted": 0, "listed": 0}
    names = {IpoStatus.OPEN: "opened", IpoStatus.CLOSED: "closed", IpoStatus.ALLOTTED: "allotted", IpoStatus.LISTED: "listed"}
    for ipo in ipo_repo.unfinished(db):
        while (nxt := next_status(ipo, today)) is not None:
            try:
                ipo.status = nxt
                if nxt == IpoStatus.ALLOTTED: allot(db, ipo)
                if nxt == IpoStatus.LISTED: list_ipo(db, ipo)
                db.commit()
                stats[names[nxt]] += 1
            except Exception:
                db.rollback(); log.exception("IPO %s: could not move to %s", ipo.id, nxt)
                break
    for ipo in ipo_repo.listed_without_instrument(db):                            # IPOs that were seeded as already listed
        ensure_instrument(db, ipo); db.commit()
    return stats
