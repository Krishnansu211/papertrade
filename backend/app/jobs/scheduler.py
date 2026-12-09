import logging
from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime
from app.core.config import settings
from app.core.db import SessionLocal
from app.providers import get_provider
from app.services import alert_service, order_service, price_service
from . import mf_jobs,ipo_jobs

log = logging.getLogger("papertrade.jobs")


def price_refresh_job():
    try:
        with SessionLocal() as db:
            price_service.refresh_prices(db, get_provider())
            order_service.match_pending(db)  
            alert_service.check_alerts(db)           # fire price alerts        # fill limit orders whose price was reached
    except Exception as e:                       # never let the job die; show the problem in /health
        log.exception("price refresh failed")
        price_service.PRICE_STATUS["error"] = str(e)[:200]


def start_scheduler() -> BackgroundScheduler:
    sch = BackgroundScheduler(daemon=True)
    sch.add_job(price_refresh_job, "interval", seconds=settings.PRICE_REFRESH_SECONDS, id="price_refresh",
                max_instances=1, coalesce=True, next_run_time=datetime.now())     # first run immediately
    sch.add_job(mf_jobs.sip_job, "interval", seconds=60, id="sip_runner", max_instances=1, coalesce=True)
    sch.add_job(mf_jobs.nav_job, "interval", hours=1, id="nav_refresh", max_instances=1, coalesce=True, next_run_time=datetime.now())
    sch.add_job(ipo_jobs.ipo_job, "interval", seconds=60, id="ipo_lifecycle", max_instances=1, coalesce=True, next_run_time=datetime.now())
    sch.start()
    return sch
