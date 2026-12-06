"""SIPs: a standing instruction to buy a fund on a schedule. run_due() is called by the scheduler every minute.
WEEKLY SIPs store the weekday (1=Mon..7=Sun) in the day column, MONTHLY SIPs store the day of month (1-28)."""
from datetime import date, timedelta
from typing import Optional
from sqlalchemy.orm import Session
from app.core.errors import AppError
from app.core.money import to_paise
from app.models import MfOrder, MfSip, User
from app.models.enums import MfOrderKind, MfOrderStatus, SipFrequency, SipStatus
from app.repositories import mf_repo
from app.schemas.mf import SipIn, SipOut
from . import mf_nav_service, mf_service, notification_service

MAX_ACTIVE_SIPS = 20


def next_on_or_after(freq: SipFrequency, day: int, frm: date) -> date:
    if freq == SipFrequency.WEEKLY:
        return frm + timedelta(days=(day - 1 - frm.weekday()) % 7)
    if frm.day <= day: return frm.replace(day=day)
    first_next = (frm.replace(day=1) + timedelta(days=32)).replace(day=1)
    return first_next.replace(day=day)


def _out(s: MfSip, name: str) -> SipOut:
    return SipOut(id=s.id, scheme_code=s.scheme_code, scheme_name=name, amount_paise=s.amount_paise, frequency=s.frequency.value,
                  day=s.day_of_month, next_run_date=s.next_run_date, status=s.status.value)


def create(db: Session, user: User, code: int, body: SipIn, today: Optional[date] = None) -> SipOut:
    scheme = mf_service._scheme(db, code)
    if mf_repo.active_sip_count(db, user.id) >= MAX_ACTIVE_SIPS: raise AppError(400, "TOO_MANY_SIPS", f"You can have at most {MAX_ACTIVE_SIPS} active SIPs.")
    freq = SipFrequency(body.frequency)
    sip = MfSip(user_id=user.id, scheme_code=code, amount_paise=to_paise(body.amount), frequency=freq, day_of_month=body.day,
                next_run_date=next_on_or_after(freq, body.day, today or date.today()), status=SipStatus.ACTIVE)
    db.add(sip); db.commit()
    return _out(sip, scheme.name)


def list_sips(db: Session, user: User):
    return [_out(s, n) for s, n in mf_repo.sip_rows(db, user.id)]


def _owned(db: Session, user: User, sip_id: int):
    row = mf_repo.sip_row(db, user.id, sip_id)
    if not row or row[0].status == SipStatus.CANCELLED: raise AppError(404, "SIP_NOT_FOUND", "SIP not found.")
    return row


def set_status(db: Session, user: User, sip_id: int, status: str, today: Optional[date] = None) -> SipOut:
    sip, name = _owned(db, user, sip_id)
    sip.status = SipStatus(status)
    if sip.status == SipStatus.ACTIVE and sip.next_run_date < (today or date.today()):      # resumed after a pause: no catch-up buying
        sip.next_run_date = next_on_or_after(sip.frequency, sip.day_of_month, today or date.today())
    db.commit()
    return _out(sip, name)


def cancel(db: Session, user: User, sip_id: int) -> SipOut:
    sip, name = _owned(db, user, sip_id)
    sip.status = SipStatus.CANCELLED; db.commit()
    return _out(sip, name)


def run_due(db: Session, today: Optional[date] = None) -> dict:
    """Execute every SIP that is due. One installment per run (no catch-up for missed days), then move to the next date.
    A failed installment (for example no cash) is recorded as FAILED and the SIP continues next period."""
    today, done, failed = today or date.today(), 0, 0
    for sip in mf_repo.due_sips(db, today):
        scheme = mf_service._scheme(db, sip.scheme_code)
        try:
            _, nav = mf_nav_service.latest_nav(db, sip.scheme_code)          # may fetch and commit, so do it BEFORE the savepoint
            with db.begin_nested():
                mf_service.execute_buy(db, sip.user_id, scheme, sip.amount_paise, MfOrderKind.SIP, sip.id, nav=nav)
            done += 1
        except AppError as e:
            failed += 1
            db.add(MfOrder(user_id=sip.user_id, scheme_code=sip.scheme_code, sip_id=sip.id, kind=MfOrderKind.SIP,
                           amount_paise=sip.amount_paise, status=MfOrderStatus.FAILED))
            notification_service.notify(db, sip.user_id, f"SIP failed: {scheme.name}", e.message, "ORDER")
        sip.next_run_date = next_on_or_after(sip.frequency, sip.day_of_month, today + timedelta(days=1))
        db.commit()
    return {"done": done, "failed": failed}
