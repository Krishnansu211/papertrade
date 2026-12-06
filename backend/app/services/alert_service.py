from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import update
from sqlalchemy.orm import Session
from app.core.errors import AppError
from app.core.money import to_paise
from app.models import Alert, User
from app.models.enums import AlertCondition, AlertStatus
from app.repositories import instrument_repo, social_repo
from app.schemas.social import AlertIn, AlertOut
from . import notification_service

MAX_ACTIVE_ALERTS = 20


def _out(row) -> AlertOut:
    a, symbol, name, ltp = row
    return AlertOut(id=a.id, symbol=symbol, name=name, condition=a.condition.value, target_price_paise=a.target_price_paise,
                    current_price_paise=ltp, status=a.status.value, triggered_at=a.triggered_at, created_at=a.created_at)


def create(db: Session, user: User, body: AlertIn) -> AlertOut:
    row = instrument_repo.by_symbol(db, body.symbol)
    if not row: raise AppError(404, "INSTRUMENT_NOT_FOUND", f"No instrument with symbol '{body.symbol.upper()}'.")
    ins, snap, _ = row
    cond, target = AlertCondition(body.condition), to_paise(body.target_price)
    if cond == AlertCondition.ABOVE and target <= snap.ltp_paise: raise AppError(400, "ALERT_ALREADY_MET", "The price is already at or above that level.")
    if cond == AlertCondition.BELOW and target >= snap.ltp_paise: raise AppError(400, "ALERT_ALREADY_MET", "The price is already at or below that level.")
    if social_repo.active_alert_count(db, user.id) >= MAX_ACTIVE_ALERTS: raise AppError(400, "TOO_MANY_ALERTS", f"You can have at most {MAX_ACTIVE_ALERTS} active alerts.")
    alert = Alert(user_id=user.id, instrument_id=ins.id, condition=cond, target_price_paise=target)
    db.add(alert); db.commit()
    return _out(social_repo.alert_row(db, user.id, alert.id))


def list_alerts(db: Session, user: User, status: Optional[AlertStatus]):
    return [_out(r) for r in social_repo.alert_rows(db, user.id, status)]


def cancel(db: Session, user: User, alert_id: int) -> AlertOut:
    if not social_repo.alert_row(db, user.id, alert_id): raise AppError(404, "ALERT_NOT_FOUND", "Alert not found.")
    n = db.execute(update(Alert).where(Alert.id == alert_id, Alert.user_id == user.id, Alert.status == AlertStatus.ACTIVE)
                   .values(status=AlertStatus.CANCELLED), execution_options={"synchronize_session": False}).rowcount
    if n == 0: raise AppError(400, "NOT_CANCELLABLE", "Only active alerts can be cancelled.")
    db.commit(); db.expire_all()
    return _out(social_repo.alert_row(db, user.id, alert_id))


def check_alerts(db: Session) -> int:
    """Called by the scheduler after each price refresh. Each alert triggers once."""
    fired = 0
    for a, symbol, ltp in social_repo.active_alerts_with_price(db):
        hit = ltp >= a.target_price_paise if a.condition == AlertCondition.ABOVE else ltp <= a.target_price_paise
        if not hit: continue
        claimed = db.execute(update(Alert).where(Alert.id == a.id, Alert.status == AlertStatus.ACTIVE).values(
            status=AlertStatus.TRIGGERED, triggered_at=datetime.now(timezone.utc)), execution_options={"synchronize_session": False}).rowcount
        if claimed:
            word = "above" if a.condition == AlertCondition.ABOVE else "below"
            notification_service.notify(db, a.user_id, f"Price alert: {symbol}", f"{symbol} is now {word} Rs {a.target_price_paise / 100:,.2f} (Rs {ltp / 100:,.2f}).", "ALERT")
            fired += 1
    db.commit()
    return fired
