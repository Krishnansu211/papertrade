from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.db import get_db
from app.services.price_service import PRICE_STATUS

router = APIRouter(tags=["System"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    """Is the app up, and can it reach the database?"""
    try:
        db.execute(text("SELECT 1")); database = "ok"
    except Exception:
        database = "down"
    return {"status": "ok" if database == "ok" else "degraded", "app": settings.APP_NAME,
            "version": settings.APP_VERSION, "database": database, "price_provider": settings.PRICE_PROVIDER,
            "prices": dict(PRICE_STATUS),
            "time_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
