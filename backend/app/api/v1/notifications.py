from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.db import get_db
from app.models import User
from app.schemas.social import NotificationPage
from app.services import notification_service as svc

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=NotificationPage)
def list_notifications(unread_only: bool = False, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
                       user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Newest first. `unread` in the response is the number for the bell badge."""
    return svc.page(db, user.id, unread_only, limit, offset)


@router.post("/read-all")
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"marked": svc.mark_all_read(db, user.id)}


@router.post("/{notification_id}/read")
def read_one(notification_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    svc.mark_read(db, user.id, notification_id)
    return {"ok": True}
