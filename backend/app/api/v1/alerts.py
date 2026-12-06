from typing import List, Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.db import get_db
from app.models import User
from app.models.enums import AlertStatus
from app.schemas.social import AlertIn, AlertOut
from app.services import alert_service as svc

router = APIRouter(prefix="/alerts", tags=["Alerts"])


@router.post("", response_model=AlertOut, status_code=201)
def create_alert(body: AlertIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get a notification when a price goes above or below your target."""
    return svc.create(db, user, body)


@router.get("", response_model=List[AlertOut])
def list_alerts(status: Optional[AlertStatus] = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.list_alerts(db, user, status)


@router.delete("/{alert_id}", response_model=AlertOut)
def cancel_alert(alert_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.cancel(db, user, alert_id)
