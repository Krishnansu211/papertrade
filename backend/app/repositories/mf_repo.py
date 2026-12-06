from datetime import date
from typing import Dict, List, Optional
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import MfHolding, MfNav, MfOrder, MfScheme, MfSip
from app.models.enums import MfCategory, MfPlan, SipStatus


def schemes_page(db: Session, category: Optional[MfCategory], plan: Optional[MfPlan], q: Optional[str], limit: int, offset: int):
    base = select(MfScheme).where(MfScheme.is_active.is_(True))
    if category: base = base.where(MfScheme.category == category)
    if plan: base = base.where(MfScheme.plan == plan)
    if q: base = base.where(MfScheme.name.ilike(f"%{q.replace('%', '').replace('_', '')}%"))
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    return total, db.scalars(base.order_by(MfScheme.name).limit(limit).offset(offset)).all()


def latest_two(db: Session, codes: List[int]) -> Dict[int, list]:
    """{code: [(date, nav) newest, (date, nav) previous]} using one query."""
    if not codes: return {}
    rn = func.row_number().over(partition_by=MfNav.scheme_code, order_by=MfNav.nav_date.desc()).label("rn")
    sub = select(MfNav.scheme_code, MfNav.nav_date, MfNav.nav, rn).where(MfNav.scheme_code.in_(codes)).subquery()
    out: Dict[int, list] = {}
    for code, d, nav, _ in db.execute(select(sub).where(sub.c.rn <= 2).order_by(sub.c.scheme_code, sub.c.rn)).all():
        out.setdefault(code, []).append((d, nav))
    return out


def nav_count(db: Session, code: int) -> int:
    return db.scalar(select(func.count()).select_from(MfNav).where(MfNav.scheme_code == code))


def nav_dates(db: Session, code: int) -> set:
    return set(db.scalars(select(MfNav.nav_date).where(MfNav.scheme_code == code)).all())


def latest_nav(db: Session, code: int) -> Optional[MfNav]:
    return db.scalar(select(MfNav).where(MfNav.scheme_code == code).order_by(MfNav.nav_date.desc()).limit(1))


def nav_on_or_before(db: Session, code: int, d: date) -> Optional[MfNav]:
    return db.scalar(select(MfNav).where(MfNav.scheme_code == code, MfNav.nav_date <= d).order_by(MfNav.nav_date.desc()).limit(1))


def nav_history(db: Session, code: int, days: int) -> List[MfNav]:
    rows = db.scalars(select(MfNav).where(MfNav.scheme_code == code).order_by(MfNav.nav_date.desc()).limit(days)).all()
    return rows[::-1]


def holding(db: Session, user_id: int, code: int) -> Optional[MfHolding]:
    return db.get(MfHolding, (user_id, code))


def holding_rows(db: Session, user_id: int):
    return db.execute(select(MfHolding, MfScheme).join(MfScheme, MfScheme.scheme_code == MfHolding.scheme_code)
                      .where(MfHolding.user_id == user_id, MfHolding.units > 0).order_by(MfScheme.name)).all()


def order_rows(db: Session, user_id: int, limit: int, offset: int):
    q = select(MfOrder, MfScheme.name).join(MfScheme, MfScheme.scheme_code == MfOrder.scheme_code).where(MfOrder.user_id == user_id)
    total = db.scalar(select(func.count()).select_from(q.with_only_columns(MfOrder.id).subquery()))
    return total, db.execute(q.order_by(MfOrder.id.desc()).limit(limit).offset(offset)).all()


def sip_rows(db: Session, user_id: int):
    return db.execute(select(MfSip, MfScheme.name).join(MfScheme, MfScheme.scheme_code == MfSip.scheme_code)
                      .where(MfSip.user_id == user_id, MfSip.status != SipStatus.CANCELLED).order_by(MfSip.id.desc())).all()


def sip_row(db: Session, user_id: int, sip_id: int):
    return db.execute(select(MfSip, MfScheme.name).join(MfScheme, MfScheme.scheme_code == MfSip.scheme_code)
                      .where(MfSip.id == sip_id, MfSip.user_id == user_id)).first()


def active_sip_count(db: Session, user_id: int) -> int:
    return db.scalar(select(func.count()).select_from(MfSip).where(MfSip.user_id == user_id, MfSip.status == SipStatus.ACTIVE))


def due_sips(db: Session, today: date):
    return db.scalars(select(MfSip).where(MfSip.status == SipStatus.ACTIVE, MfSip.next_run_date <= today).order_by(MfSip.id)).all()
