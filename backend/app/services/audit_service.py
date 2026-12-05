from typing import Optional
from sqlalchemy.orm import Session
from app.models import AuditLog


def record(db: Session, user_id: Optional[int], action: str, entity: Optional[str] = None,
           entity_id=None, meta: Optional[dict] = None) -> None:
    """Adds an audit row to the current transaction. The caller commits."""
    db.add(AuditLog(user_id=user_id, action=action, entity=entity,
                    entity_id=str(entity_id) if entity_id is not None else None, meta=meta))
