import logging
from app.core.db import SessionLocal
from app.repositories import mf_repo
from app.services import mf_nav_service, sip_service
from app.models import MfScheme
from sqlalchemy import select

log = logging.getLogger("papertrade.jobs")


def sip_job():
    try:
        with SessionLocal() as db:
            sip_service.run_due(db)
    except Exception:
        log.exception("SIP job failed")


def nav_job():
    try:
        with SessionLocal() as db:
            codes = db.scalars(select(MfScheme.scheme_code).where(MfScheme.is_active.is_(True))).all()
            mf_nav_service.refresh_all(db, codes)
    except Exception:
        log.exception("NAV job failed")
