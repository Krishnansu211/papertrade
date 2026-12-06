"""NSE/BSE trading hours (IST). The order engine will reuse this for ENFORCE_MARKET_HOURS."""
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

IST = timezone(timedelta(hours=5, minutes=30))
PRE_OPEN, OPEN, CLOSE = time(9, 0), time(9, 15), time(15, 30)

# Exchange holidays are not built in. Add dates here, for example: {date(2026, 12, 25)}.
# Check the official NSE holiday list before relying on it.
HOLIDAYS: set = set()


def is_trading_day(d: date) -> bool:
    return d.weekday() < 5 and d not in HOLIDAYS


def next_open_after(now: datetime) -> datetime:
    d = now.date()
    if is_trading_day(d) and now < datetime.combine(d, OPEN, IST):
        return datetime.combine(d, OPEN, IST)
    d += timedelta(days=1)
    while not is_trading_day(d):
        d += timedelta(days=1)
    return datetime.combine(d, OPEN, IST)


def market_status(now: Optional[datetime] = None) -> dict:
    now = (now or datetime.now(IST)).astimezone(IST)
    t = now.time()
    if is_trading_day(now.date()) and OPEN <= t < CLOSE: session = "OPEN"
    elif is_trading_day(now.date()) and PRE_OPEN <= t < OPEN: session = "PRE_OPEN"
    else: session = "CLOSED"
    close_at = datetime.combine(now.date(), CLOSE, IST) if session == "OPEN" else None
    return {"open": session == "OPEN", "session": session, "now_ist": now.isoformat(timespec="seconds"),
            "next_open_ist": None if session == "OPEN" else next_open_after(now).isoformat(timespec="seconds"),
            "closes_at_ist": close_at.isoformat(timespec="seconds") if close_at else None}
