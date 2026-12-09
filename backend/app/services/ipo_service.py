"""What a user can do with an IPO: browse, apply (money is blocked), cancel while open.
The rest of the life cycle (close, allotment, refund, listing) is in ipo_lifecycle.py and runs by itself."""
from datetime import date, datetime, timezone
from typing import Optional
from sqlalchemy.orm import Session
from app.core.errors import AppError
from app.models import Ipo, IpoApplication, User
from app.models.enums import IpoAppStatus, IpoStatus
from app.repositories import ipo_repo
from app.schemas.ipo import ApplicationOut, ApplyIn, IpoOut, IpoPage
from . import notification_service, wallet_service

RETAIL_LIMIT_PAISE = 200_000 * 100           # Rs 2,00,000 per application (retail category)
ORDER = {IpoStatus.OPEN: 0, IpoStatus.UPCOMING: 1, IpoStatus.CLOSED: 2, IpoStatus.ALLOTTED: 3, IpoStatus.LISTED: 4}


def _max_lots(ipo: Ipo) -> int:
    return max(1, RETAIL_LIMIT_PAISE // (ipo.lot_size * ipo.price_max_paise))


def _out(ipo: Ipo, sector: Optional[str]) -> IpoOut:
    gain = round((ipo.listing_price_paise - ipo.price_max_paise) / ipo.price_max_paise * 100, 2) if ipo.listing_price_paise else None
    return IpoOut(id=ipo.id, name=ipo.name, symbol=ipo.symbol, sector=sector, about=ipo.about, price_min_paise=ipo.price_min_paise,
                  price_max_paise=ipo.price_max_paise, lot_size=ipo.lot_size, min_investment_paise=ipo.lot_size * ipo.price_max_paise,
                  max_lots=_max_lots(ipo), issue_size_paise=ipo.issue_size_paise, open_date=ipo.open_date, close_date=ipo.close_date,
                  allotment_date=ipo.allotment_date, listing_date=ipo.listing_date, subscription_x=ipo.subscription_x,
                  status=ipo.status.value, listing_price_paise=ipo.listing_price_paise, listing_gain_pct=gain)


def _app_out(a: IpoApplication, ipo: Ipo) -> ApplicationOut:
    paid = a.allotted_qty * ipo.price_max_paise if a.status == IpoAppStatus.ALLOTTED else 0
    return ApplicationOut(id=a.id, ipo_id=ipo.id, ipo_name=ipo.name, symbol=ipo.symbol, ipo_status=ipo.status.value, lots=a.lots,
                          lot_size=ipo.lot_size, price_paise=a.bid_price_paise, blocked_paise=a.blocked_paise, status=a.status.value,
                          allotted_qty=a.allotted_qty, amount_paid_paise=paid, applied_at=a.applied_at)


def list_ipos(db: Session, status: Optional[IpoStatus]) -> IpoPage:
    rows = [(i, s) for i, s in ipo_repo.all_ipos(db) if not status or i.status == status]
    rows.sort(key=lambda r: (ORDER[r[0].status], r[0].open_date if r[0].status in (IpoStatus.OPEN, IpoStatus.UPCOMING) else date.max,
                             -r[0].listing_date.toordinal()))
    return IpoPage(total=len(rows), items=[_out(i, s) for i, s in rows])


def get_ipo(db: Session, ipo_id: int) -> IpoOut:
    row = ipo_repo.ipo_row(db, ipo_id)
    if not row: raise AppError(404, "IPO_NOT_FOUND", "IPO not found.")
    return _out(*row)


def _is_open(ipo: Ipo, today: date) -> bool:
    return ipo.status in (IpoStatus.UPCOMING, IpoStatus.OPEN) and ipo.open_date <= today <= ipo.close_date


def apply(db: Session, user: User, ipo_id: int, body: ApplyIn, today: Optional[date] = None) -> ApplicationOut:
    today = today or date.today()
    row = ipo_repo.ipo_row(db, ipo_id)
    if not row: raise AppError(404, "IPO_NOT_FOUND", "IPO not found.")
    ipo = row[0]
    if not _is_open(ipo, today): raise AppError(400, "IPO_NOT_OPEN", f"{ipo.name} is not open for applications.")
    if body.lots > _max_lots(ipo): raise AppError(400, "EXCEEDS_LIMIT", f"The retail limit is Rs 2,00,000 per application, which is {_max_lots(ipo)} lot(s) here.")
    price = ipo.price_max_paise
    cost = body.lots * ipo.lot_size * price
    app = ipo_repo.application(db, user.id, ipo.id)
    if app and app.status != IpoAppStatus.CANCELLED: raise AppError(409, "ALREADY_APPLIED", "You have already applied to this IPO. Cancel it first to change it.")
    try:
        if app:                                                   # re-applying after a cancel reuses the same row
            app.lots, app.bid_price_paise, app.blocked_paise, app.status = body.lots, price, cost, IpoAppStatus.APPLIED
            app.allotted_qty, app.applied_at = 0, datetime.now(timezone.utc)
        else:
            app = IpoApplication(user_id=user.id, ipo_id=ipo.id, lots=body.lots, bid_price_paise=price, blocked_paise=cost)
            db.add(app)
        db.flush()
        wallet_service.block(db, user.id, cost, "ipo_application", app.id, f"IPO bid: {ipo.name} {body.lots} lot(s)")
        notification_service.notify(db, user.id, f"IPO application submitted: {ipo.name}",
                                    f"{body.lots} lot(s) at Rs {price / 100:,.2f}. Rs {cost / 100:,.2f} is blocked until allotment.", "IPO")
        db.commit()
    except AppError:
        db.rollback(); raise
    return _app_out(app, ipo)


def cancel(db: Session, user: User, app_id: int, today: Optional[date] = None) -> ApplicationOut:
    today = today or date.today()
    row = ipo_repo.application_row(db, user.id, app_id)
    if not row: raise AppError(404, "APPLICATION_NOT_FOUND", "Application not found.")
    app, ipo = row
    if app.status != IpoAppStatus.APPLIED or not _is_open(ipo, today):
        raise AppError(400, "NOT_CANCELLABLE", "An application can be cancelled only while the IPO is still open.")
    wallet_service.release(db, user.id, app.blocked_paise, "ipo_application", app.id, f"IPO bid cancelled: {ipo.name}")
    app.status, app.blocked_paise = IpoAppStatus.CANCELLED, 0
    notification_service.notify(db, user.id, f"IPO application cancelled: {ipo.name}", "Your blocked money was released.", "IPO")
    db.commit()
    return _app_out(app, ipo)


def my_applications(db: Session, user: User):
    return [_app_out(a, i) for a, i in ipo_repo.application_rows(db, user.id)]
