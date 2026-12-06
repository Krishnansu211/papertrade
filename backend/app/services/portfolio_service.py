from sqlalchemy.orm import Session
from app.repositories import order_repo, wallet_repo
from app.schemas.portfolio import HoldingOut, HoldingsOut, SummaryOut


def holdings(db: Session, user_id: int) -> HoldingsOut:
    items = []
    for h, symbol, name, snap in order_repo.holding_rows(db, user_id):
        invested, current = h.qty * h.avg_price_paise, h.qty * snap.ltp_paise
        items.append(HoldingOut(symbol=symbol, name=name, qty=h.qty, avg_price_paise=h.avg_price_paise, ltp_paise=snap.ltp_paise,
                                invested_paise=invested, current_paise=current, pnl_paise=current - invested,
                                pnl_pct=round((current - invested) / invested * 100, 2) if invested else 0.0,
                                day_change_paise=h.qty * (snap.ltp_paise - snap.prev_close_paise)))
    return HoldingsOut(items=items)


def summary(db: Session, user_id: int) -> SummaryOut:
    hs = holdings(db, user_id).items
    invested, current = sum(h.invested_paise for h in hs), sum(h.current_paise for h in hs)
    cash, blocked = wallet_repo.balances(db, user_id)
    return SummaryOut(cash_paise=cash, blocked_paise=blocked, invested_paise=invested, current_paise=current,
                      pnl_paise=current - invested, pnl_pct=round((current - invested) / invested * 100, 2) if invested else 0.0,
                      day_pnl_paise=sum(h.day_change_paise for h in hs), total_value_paise=cash + blocked + current, holdings_count=len(hs))
