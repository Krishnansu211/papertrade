import logging
from app.core.db import SessionLocal
from app.services import ipo_lifecycle

log = logging.getLogger("papertrade.jobs")


def ipo_job():
    try:
        with SessionLocal() as db:
            ipo_lifecycle.advance(db)
    except Exception:
        log.exception("IPO job failed")
