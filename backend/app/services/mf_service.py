"""Mutual fund buying and selling. Same safety rules as the stock engine:
cash moves only through wallet_service, everything in one transaction, units rounded in the house's favour."""
from datetime import date, timedelta
from decimal import ROUND_CEILING, ROUND_DOWN, ROUND_HALF_UP, Decimal
from typing import Optional
from sqlalchemy import delete
from sqlalchemy.orm import Session
from app.core.errors import AppError
from app.core.money import to_paise
from app.models import MfHolding, MfOrder, MfScheme, User
from app.models.enums import LedgerType, MfCategory, MfOrderKind, MfOrderStatus, MfPlan
from app.providers.nav import get_nav_provider
from app.repositories import mf_repo
from app.schemas.mf import (BuyIn, MfHoldingOut, MfHoldingsOut, MfOrderOut, MfOrderPage, NavPoint, RedeemIn, SchemeDetailOut,
                            SchemeOut, SchemePage)
from . import mf_nav_service, notification_service, wallet_service

U4, N4 = Decimal("0.0001"), Decimal("0.0001")
RETURN_PERIODS = {"1m": 30, "3m": 91, "6m": 182, "1y": 365}


def _scheme(db: Session, code: int) -> MfScheme:
    s = db.get(MfScheme, code)
    if not s or not s.is_active: raise AppError(404, "SCHEME_NOT_FOUND", f"No mutual fund with code {code}.")
    return s


def _scheme_out(s: MfScheme, navs: list) -> dict:
    nav = navs[0] if navs else None
    change = None
    if len(navs) == 2 and navs[1][1]: change = round(float((navs[0][1] - navs[1][1]) / navs[1][1] * 100), 2)
    return dict(scheme_code=s.scheme_code, name=s.name, amc=s.amc, category=s.category.value, plan=s.plan.value, option=s.option.value,
                risk_level=s.risk_level, nav=nav[1] if nav else None, nav_date=nav[0] if nav else None, change_pct=change)


def list_schemes(db: Session, category: Optional[MfCategory], plan: Optional[MfPlan], q: Optional[str], limit: int, offset: int) -> SchemePage:
    total, rows = mf_repo.schemes_page(db, category, plan, q, limit, offset)
    navs = mf_repo.latest_two(db, [s.scheme_code for s in rows])
    return SchemePage(total=total, limit=limit, offset=offset, items=[SchemeOut(**_scheme_out(s, navs.get(s.scheme_code, []))) for s in rows])


def scheme_detail(db: Session, code: int) -> SchemeDetailOut:
    s = _scheme(db, code)
    mf_nav_service.refresh_scheme(db, code)
    navs = mf_repo.latest_two(db, [code]).get(code, [])
    returns = {k: None for k in RETURN_PERIODS}
    if navs:
        latest_date, latest = navs[0]
        for key, days in RETURN_PERIODS.items():
            old = mf_repo.nav_on_or_before(db, code, latest_date - timedelta(days=days))
            if old and old.nav_date >= latest_date - timedelta(days=days + 7) and old.nav:        # only if history really reaches back
                returns[key] = round(float((latest - old.nav) / old.nav * 100), 2)
    return SchemeDetailOut(**_scheme_out(s, navs), returns_pct=returns, nav_source=get_nav_provider().name)


def nav_history(db: Session, code: int, days: int):
    _scheme(db, code); mf_nav_service.refresh_scheme(db, code)
    return [NavPoint(date=r.nav_date, nav=r.nav) for r in mf_repo.nav_history(db, code, days)]


def _avg_nav(invested_paise: int, units: Decimal) -> Decimal:
    return (Decimal(invested_paise) / 100 / units).quantize(N4, rounding=ROUND_HALF_UP)


def execute_buy(db: Session, user_id: int, scheme: MfScheme, amount_paise: int, kind: MfOrderKind, sip_id: Optional[int] = None,
                nav: Optional[Decimal] = None) -> MfOrder:
    """Runs in the caller's transaction or savepoint. Raises AppError to abort everything it did.
    Pass `nav` when calling inside a savepoint: fetching a NAV commits, which is not allowed in there."""
    if nav is None: _, nav = mf_nav_service.latest_nav(db, scheme.scheme_code)
    units = (Decimal(amount_paise) / 100 / nav).quantize(U4, rounding=ROUND_DOWN)
    if units <= 0: raise AppError(400, "AMOUNT_TOO_SMALL", "This amount is too small to buy any units.")
    order = MfOrder(user_id=user_id, scheme_code=scheme.scheme_code, sip_id=sip_id, kind=kind, amount_paise=amount_paise,
                    units=units, nav_used=nav, status=MfOrderStatus.COMPLETED)
    db.add(order); db.flush()
    note = f"{'SIP' if kind == MfOrderKind.SIP else 'Buy'}: {scheme.name} {units} units @ {nav}"
    wallet_service.debit(db, user_id, amount_paise, LedgerType.SIP if kind == MfOrderKind.SIP else LedgerType.MF_BUY, "mf_order", order.id, note[:255])
    h = mf_repo.holding(db, user_id, scheme.scheme_code)
    if h:
        h.units, h.invested_paise = h.units + units, h.invested_paise + amount_paise
        h.avg_nav = _avg_nav(h.invested_paise, h.units)
    else:
        db.add(MfHolding(user_id=user_id, scheme_code=scheme.scheme_code, units=units, avg_nav=_avg_nav(amount_paise, units), invested_paise=amount_paise))
    notification_service.notify(db, user_id, f"{'SIP installment' if kind == MfOrderKind.SIP else 'Mutual fund purchase'}: Rs {amount_paise / 100:,.2f}",
                                f"{scheme.name}: {units} units at NAV {nav}", "ORDER")
    return order


def _order_out(o: MfOrder, name: str) -> MfOrderOut:
    return MfOrderOut(id=o.id, scheme_code=o.scheme_code, scheme_name=name, kind=o.kind.value, amount_paise=o.amount_paise, units=o.units,
                      nav_used=o.nav_used, status=o.status.value, sip_id=o.sip_id, placed_at=o.placed_at)


def buy(db: Session, user: User, code: int, body: BuyIn) -> MfOrderOut:
    scheme = _scheme(db, code)
    try:
        _, nav = mf_nav_service.latest_nav(db, code)
        order = execute_buy(db, user.id, scheme, to_paise(body.amount), MfOrderKind.LUMPSUM, nav=nav)
        db.commit()
    except AppError:
        db.rollback(); raise
    return _order_out(order, scheme.name)


def redeem(db: Session, user: User, code: int, body: RedeemIn) -> MfOrderOut:
    scheme = _scheme(db, code)
    h = mf_repo.holding(db, user.id, code)
    if not h or h.units <= 0: raise AppError(400, "INSUFFICIENT_UNITS", "You do not hold units of this fund.")
    nav_date, nav = mf_nav_service.latest_nav(db, code)
    if body.all: units = h.units
    elif body.units is not None: units = body.units
    else: units = (Decimal(to_paise(body.amount)) / 100 / nav).quantize(U4, rounding=ROUND_CEILING)      # enough units to cover the amount
    if units > h.units:
        raise AppError(400, "INSUFFICIENT_UNITS", f"You hold {h.units} units; you asked to redeem {units}.")
    proceeds = int((units * nav * 100).to_integral_value(rounding=ROUND_DOWN))
    if proceeds <= 0: raise AppError(400, "AMOUNT_TOO_SMALL", "This redemption is too small.")
    try:
        order = MfOrder(user_id=user.id, scheme_code=code, kind=MfOrderKind.REDEEM, amount_paise=proceeds, units=units,
                        nav_used=nav, status=MfOrderStatus.COMPLETED)
        db.add(order); db.flush()
        wallet_service.credit(db, user.id, proceeds, LedgerType.MF_SELL, "mf_order", order.id, f"Redeem: {scheme.name} {units} units @ {nav}"[:255])
        if units == h.units:
            db.execute(delete(MfHolding).where(MfHolding.user_id == user.id, MfHolding.scheme_code == code))
        else:
            h.invested_paise -= int((Decimal(h.invested_paise) * units / h.units).to_integral_value(rounding=ROUND_HALF_UP))
            h.units -= units
        notification_service.notify(db, user.id, f"Mutual fund redemption: Rs {proceeds / 100:,.2f}", f"{scheme.name}: {units} units at NAV {nav}", "ORDER")
        db.commit()
    except AppError:
        db.rollback(); raise
    return _order_out(order, scheme.name)


def holdings(db: Session, user_id: int) -> MfHoldingsOut:
    items = []
    for h, s in mf_repo.holding_rows(db, user_id):
        nav_date, nav = mf_nav_service.latest_nav(db, s.scheme_code)
        current = int((h.units * nav * 100).to_integral_value(rounding=ROUND_DOWN))
        items.append(MfHoldingOut(scheme_code=s.scheme_code, name=s.name, category=s.category.value, units=h.units, avg_nav=h.avg_nav, nav=nav,
                                  nav_date=nav_date, invested_paise=h.invested_paise, current_paise=current, pnl_paise=current - h.invested_paise,
                                  pnl_pct=round((current - h.invested_paise) / h.invested_paise * 100, 2) if h.invested_paise else 0.0))
    inv, cur = sum(i.invested_paise for i in items), sum(i.current_paise for i in items)
    return MfHoldingsOut(items=items, invested_paise=inv, current_paise=cur, pnl_paise=cur - inv, pnl_pct=round((cur - inv) / inv * 100, 2) if inv else 0.0)


def orders(db: Session, user_id: int, limit: int, offset: int) -> MfOrderPage:
    total, rows = mf_repo.order_rows(db, user_id, limit, offset)
    return MfOrderPage(total=total, limit=limit, offset=offset, items=[_order_out(o, n) for o, n in rows])
