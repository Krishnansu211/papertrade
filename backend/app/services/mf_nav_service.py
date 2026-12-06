"""Keeps mf_nav filled. NAVs are real (mfapi.in) and stored; we never invent a NAV for a real fund."""
import logging, time
from datetime import date
from decimal import Decimal
from typing import Tuple
from sqlalchemy.orm import Session
from app.core.errors import AppError
from app.models import MfNav
from app.providers.nav import get_nav_provider
from app.repositories import mf_repo

log = logging.getLogger("papertrade.mf")
REFRESH_SECONDS = 3600
HISTORY_DAYS = 400
_last_refresh: dict = {}


def _store(db: Session, code: int, rows) -> int:
    have, added = mf_repo.nav_dates(db, code), 0
    for d, nav in rows:
        if d not in have:
            db.add(MfNav(scheme_code=code, nav_date=d, nav=nav)); added += 1
    db.commit()
    return added


def refresh_scheme(db: Session, code: int, force: bool = False) -> None:
    """Fetch NAVs from the provider if we have none, or if the last fetch was over an hour ago."""
    has_rows = mf_repo.nav_count(db, code) > 0
    if not force and has_rows and time.monotonic() - _last_refresh.get(code, -1e9) < REFRESH_SECONDS: return
    provider = get_nav_provider()
    try:
        rows = [provider.latest(code)] if mf_repo.nav_count(db, code) >= 30 else provider.history(code, HISTORY_DAYS)
    except Exception as e:
        log.warning("NAV fetch failed for %s: %s", code, e)
        _last_refresh[code] = time.monotonic() - REFRESH_SECONDS + 60       # retry in about a minute, do not hammer the API
        return
    _store(db, code, rows)
    _last_refresh[code] = time.monotonic()


def latest_nav(db: Session, code: int) -> Tuple[date, Decimal]:
    refresh_scheme(db, code)
    row = mf_repo.latest_nav(db, code)
    if row is None:
        raise AppError(503, "NAV_UNAVAILABLE", "NAV for this fund could not be fetched right now. Please try again in a few minutes.")
    return row.nav_date, row.nav


def refresh_all(db: Session, codes) -> int:
    ok = 0
    for code in codes:
        try:
            refresh_scheme(db, code, force=True); ok += 1
        except Exception:
            log.exception("NAV refresh failed for %s", code)
    return ok
