from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import update
from sqlalchemy.orm import Session
from app.core.errors import AppError
from app.models import Notification
from app.repositories import social_repo
from app.schemas.social import NotificationOut, NotificationPage


def notify(db: Session, user_id: int, title: str, body: Optional[str] = None, kind: str = "INFO") -> None:
    """Adds a notification to the current transaction. The caller commits, so it is saved together with whatever caused it."""
    db.add(Notification(user_id=user_id, title=title[:160], body=body, kind=kind))


def _out(n: Notification) -> NotificationOut:
    return NotificationOut(id=n.id, title=n.title, body=n.body, kind=n.kind, read=n.read_at is not None, created_at=n.created_at)


def page(db: Session, user_id: int, unread_only: bool, limit: int, offset: int) -> NotificationPage:
    total, unread, rows = social_repo.notification_page(db, user_id, unread_only, limit, offset)
    return NotificationPage(total=total, unread=unread, limit=limit, offset=offset, items=[_out(n) for n in rows])


def mark_read(db: Session, user_id: int, notification_id: int) -> None:
    exists = db.get(Notification, notification_id)
    if not exists or exists.user_id != user_id: raise AppError(404, "NOTIFICATION_NOT_FOUND", "Notification not found.")
    db.execute(update(Notification).where(Notification.id == notification_id, Notification.read_at.is_(None))
               .values(read_at=datetime.now(timezone.utc)), execution_options={"synchronize_session": False})
    db.commit()


def mark_all_read(db: Session, user_id: int) -> int:
    n = db.execute(update(Notification).where(Notification.user_id == user_id, Notification.read_at.is_(None))
                   .values(read_at=datetime.now(timezone.utc)), execution_options={"synchronize_session": False}).rowcount
    db.commit()
    return n
