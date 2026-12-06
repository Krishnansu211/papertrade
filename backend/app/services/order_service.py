"""The trading engine. Delivery orders only (Market and Limit).

How an order moves:
  place_order -> validate -> insert PENDING -> if it can fill now: _fill() -> EXECUTED
  Limit orders that cannot fill yet wait; match_pending() (run by the scheduler after every price refresh) fills them.

Safety rules:
  * _fill() claims the order with a conditional UPDATE (PENDING -> EXECUTED), so it can never fill twice.
  * Cash moves only through wallet_service, so the ledger always adds up.
  * Each fill runs in a SAVEPOINT: if anything fails, cash, holdings and the order are all rolled back together.
  * Pending BUY limit orders do not reserve cash. If cash is short when the price is hit, the order is REJECTED.
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.errors import AppError
from app.core.market_hours import market_status
from app.core.money import to_paise
from app.models import Holding, Instrument, Order, PriceSnapshot, Trade, User
from app.models.enums import InstrumentType, LedgerType, OrderStatus, OrderType, Product, Side
from app.repositories import instrument_repo, order_repo, wallet_repo
from app.schemas.order import ChargesOut, EstimateOut, OrderIn, OrderOut, OrderPage
from . import audit_service, charges as charges_calc, notification_service, wallet_service

MAX_ORDER_VALUE_PAISE = 10_000_000 * 100          # Rs 1 crore per order
TRADABLE = (InstrumentType.STOCK, InstrumentType.ETF)


def _closed_check():
    if settings.ENFORCE_MARKET_HOURS and not market_status()["open"]:
        raise AppError(400, "MARKET_CLOSED", "The market is closed. Trading hours are Mon-Fri 9:15 to 15:30 IST.")


def _tradable(db: Session, symbol: str):
    row = instrument_repo.by_symbol(db, symbol)
    if not row: raise AppError(404, "INSTRUMENT_NOT_FOUND", f"No instrument with symbol '{symbol.upper()}'.")
    ins, snap, _ = row
    if ins.type not in TRADABLE: raise AppError(400, "NOT_TRADABLE", f"{ins.symbol} is an index and cannot be traded.")
    if snap is None: raise AppError(400, "NO_PRICE", f"No price available for {ins.symbol} yet.")
    return ins, snap


def _charges_out(c) -> ChargesOut:
    return ChargesOut(brokerage_paise=c.brokerage_paise, stt_paise=c.stt_paise, exchange_fee_paise=c.exchange_fee_paise,
                      gst_paise=c.gst_paise, stamp_duty_paise=c.stamp_duty_paise, total_paise=c.total_paise)


def to_out(order: Order, symbol: str, name: str, trade: Optional[Trade]) -> OrderOut:
    ch = None
    if trade:
        ch = ChargesOut(brokerage_paise=trade.brokerage_paise, stt_paise=trade.stt_paise, exchange_fee_paise=trade.exchange_fee_paise,
                        gst_paise=trade.gst_paise, stamp_duty_paise=trade.stamp_duty_paise,
                        total_paise=trade.brokerage_paise + trade.stt_paise + trade.exchange_fee_paise + trade.gst_paise + trade.stamp_duty_paise)
    return OrderOut(id=order.id, symbol=symbol, name=name, side=order.side.value, order_type=order.order_type.value,
                    product=order.product.value, qty=order.qty, filled_qty=order.filled_qty, limit_price_paise=order.limit_price_paise,
                    avg_price_paise=order.avg_price_paise, value_paise=order.avg_price_paise * order.filled_qty if order.avg_price_paise else None,
                    status=order.status.value, reject_reason=order.reject_reason, charges=ch, placed_at=order.placed_at)


def _out(db: Session, order_id: int, user_id: int) -> OrderOut:
    db.expire_all()
    return to_out(*order_repo.get_row(db, order_id, user_id))


def _round_div(num: int, den: int) -> int:
    return (2 * num + den) // (2 * den)


# ---------------------------------------------------------------- filling
def _fill(db: Session, order: Order, symbol: str, price: int) -> None:
    """Runs inside the caller's transaction/savepoint. Raises AppError to abort everything it did."""
    claim = db.execute(update(Order).where(Order.id == order.id, Order.status == OrderStatus.PENDING).values(
        status=OrderStatus.EXECUTED, filled_qty=order.qty, avg_price_paise=price, updated_at=datetime.now(timezone.utc)),
        execution_options={"synchronize_session": False})
    if claim.rowcount == 0: raise AppError(409, "ORDER_NOT_PENDING", "This order is no longer pending.")
    uid, qty, value = order.user_id, order.qty, price * order.qty
    ch = charges_calc.calculate(order.side, value)
    note = f"{order.side.value} {qty} {symbol} @ {price / 100:.2f}"
    if order.side == Side.BUY:
        wallet_service.debit(db, uid, value, LedgerType.BUY, "order", order.id, note)
        wallet_service.debit(db, uid, ch.total_paise, LedgerType.CHARGES, "order", order.id, f"Charges: {note}")
        h = order_repo.holding(db, uid, order.instrument_id)
        if h:
            new_qty = h.qty + qty
            h.avg_price_paise, h.qty = _round_div(h.qty * h.avg_price_paise + value, new_qty), new_qty
        else:
            db.add(Holding(user_id=uid, instrument_id=order.instrument_id, qty=qty, avg_price_paise=price))
    else:
        h = order_repo.holding(db, uid, order.instrument_id)
        if not h or h.qty < qty: raise AppError(400, "INSUFFICIENT_HOLDINGS", f"You do not hold {qty} shares of {symbol}.")
        if h.qty == qty: db.delete(h)
        else: h.qty -= qty
        wallet_service.credit(db, uid, value, LedgerType.SELL, "order", order.id, note)
        wallet_service.debit(db, uid, ch.total_paise, LedgerType.CHARGES, "order", order.id, f"Charges: {note}")
    db.add(Trade(order_id=order.id, qty=qty, price_paise=price, brokerage_paise=ch.brokerage_paise, stt_paise=ch.stt_paise,
                 gst_paise=ch.gst_paise, stamp_duty_paise=ch.stamp_duty_paise, exchange_fee_paise=ch.exchange_fee_paise))
    audit_service.record(db, uid, "ORDER_EXECUTED", "order", order.id, {"price_paise": price, "qty": qty})
    notification_service.notify(db, uid, f"Order executed: {note}", f"Charges: Rs {ch.total_paise / 100:,.2f}", "ORDER")


def _try_fill(db: Session, order: Order, symbol: str, price: int) -> bool:
    """Fill in a savepoint. On failure the order becomes REJECTED and everything else is left untouched."""
    try:
        with db.begin_nested():
            _fill(db, order, symbol, price)
        return True
    except AppError as e:
        db.execute(update(Order).where(Order.id == order.id, Order.status == OrderStatus.PENDING).values(
            status=OrderStatus.REJECTED, reject_reason=e.message), execution_options={"synchronize_session": False})
        notification_service.notify(db, order.user_id, f"Order rejected: {symbol}", e.message, "ORDER")
        return False


def _can_fill_now(side: Side, order_type: OrderType, limit: Optional[int], ltp: int) -> bool:
    if order_type == OrderType.MARKET: return True
    return ltp <= limit if side == Side.BUY else ltp >= limit


# ---------------------------------------------------------------- public API
def place_order(db: Session, user: User, body: OrderIn, idempotency_key: Optional[str] = None) -> OrderOut:
    if idempotency_key:
        if len(idempotency_key) > 64: raise AppError(400, "INVALID_IDEMPOTENCY_KEY", "Idempotency-Key must be 64 characters or fewer.")
        existing = order_repo.by_idempotency(db, user.id, idempotency_key)
        if existing: return _out(db, existing.id, user.id)           # a retry: return the original, do not trade again
    ins, snap = _tradable(db, body.symbol)
    _closed_check()
    side, otype = Side(body.side), OrderType(body.order_type)
    limit = to_paise(body.limit_price) if otype == OrderType.LIMIT else None
    ltp = snap.ltp_paise
    worst_price = limit if (otype == OrderType.LIMIT and side == Side.BUY) else ltp
    if body.qty * worst_price > MAX_ORDER_VALUE_PAISE: raise AppError(400, "ORDER_TOO_LARGE", "Order value is above Rs 1 crore.")
    if side == Side.BUY:
        value = body.qty * worst_price
        need = value + charges_calc.calculate(side, value).total_paise
        if wallet_repo.balances(db, user.id)[0] < need:
            raise AppError(400, "INSUFFICIENT_FUNDS", f"Not enough cash. You need about Rs {need / 100:,.2f}.")
    else:
        h = order_repo.holding(db, user.id, ins.id)
        free = (h.qty if h else 0) - order_repo.pending_sell_qty(db, user.id, ins.id)
        if body.qty > free: raise AppError(400, "INSUFFICIENT_HOLDINGS", f"You can sell at most {max(free, 0)} shares of {ins.symbol} (pending sell orders included).")
    order = Order(user_id=user.id, instrument_id=ins.id, side=side, order_type=otype, product=Product.DELIVERY, qty=body.qty,
                  limit_price_paise=limit, status=OrderStatus.PENDING, idempotency_key=idempotency_key)
    db.add(order)
    try:
        db.flush()
    except IntegrityError:                                           # two identical requests raced
        db.rollback()
        existing = order_repo.by_idempotency(db, user.id, idempotency_key or "")
        if existing: return _out(db, existing.id, user.id)
        raise
    audit_service.record(db, user.id, "ORDER_PLACED", "order", order.id, {"symbol": ins.symbol, "side": side.value, "qty": body.qty})
    if _can_fill_now(side, otype, limit, ltp): _try_fill(db, order, ins.symbol, ltp)
    db.commit()
    return _out(db, order.id, user.id)


def cancel_order(db: Session, user: User, order_id: int) -> OrderOut:
    if not order_repo.get_row(db, order_id, user.id): raise AppError(404, "ORDER_NOT_FOUND", "Order not found.")
    n = db.execute(update(Order).where(Order.id == order_id, Order.user_id == user.id, Order.status == OrderStatus.PENDING)
                   .values(status=OrderStatus.CANCELLED), execution_options={"synchronize_session": False}).rowcount
    if n == 0: raise AppError(400, "NOT_CANCELLABLE", "Only pending orders can be cancelled.")
    audit_service.record(db, user.id, "ORDER_CANCELLED", "order", order_id)
    db.commit()
    return _out(db, order_id, user.id)


def get_order(db: Session, user: User, order_id: int) -> OrderOut:
    row = order_repo.get_row(db, order_id, user.id)
    if not row: raise AppError(404, "ORDER_NOT_FOUND", "Order not found.")
    return to_out(*row)


def list_orders(db: Session, user: User, status: Optional[OrderStatus], limit: int, offset: int) -> OrderPage:
    total, rows = order_repo.list_rows(db, user.id, status, limit, offset)
    return OrderPage(total=total, limit=limit, offset=offset, items=[to_out(*r) for r in rows])


def estimate(db: Session, symbol: str, side: str, qty: int, price: Optional[Decimal]) -> EstimateOut:
    ins, snap = _tradable(db, symbol)
    p = to_paise(price) if price else snap.ltp_paise
    value, ch = p * qty, charges_calc.calculate(side, p * qty)
    return EstimateOut(symbol=ins.symbol, side=side, qty=qty, price_paise=p, value_paise=value, charges=_charges_out(ch),
                       total_paise=value + ch.total_paise if side == "BUY" else value - ch.total_paise)


def match_pending(db: Session) -> int:
    """Called by the scheduler after each price refresh. Fills limit orders whose price has been reached. Oldest first."""
    if settings.ENFORCE_MARKET_HOURS and not market_status()["open"]: return 0
    filled = 0
    for order in order_repo.pending_orders(db):
        snap = db.get(PriceSnapshot, order.instrument_id)
        if not snap or order.order_type != OrderType.LIMIT: continue
        if _can_fill_now(order.side, order.order_type, order.limit_price_paise, snap.ltp_paise):
            symbol = db.get(Instrument, order.instrument_id).symbol
            filled += _try_fill(db, order, symbol, snap.ltp_paise)
            db.commit()
    return filled
