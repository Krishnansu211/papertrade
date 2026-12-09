from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Instrument, Ipo, IpoApplication, Sector
from app.models.enums import InstrumentType, IpoAppStatus


def all_ipos(db: Session):
    return db.execute(select(Ipo, Sector.name).outerjoin(Sector, Sector.id == Ipo.sector_id).order_by(Ipo.open_date.desc(), Ipo.id.desc())).all()


def ipo_row(db: Session, ipo_id: int):
    return db.execute(select(Ipo, Sector.name).outerjoin(Sector, Sector.id == Ipo.sector_id).where(Ipo.id == ipo_id)).first()


def application(db: Session, user_id: int, ipo_id: int) -> Optional[IpoApplication]:
    return db.scalar(select(IpoApplication).where(IpoApplication.user_id == user_id, IpoApplication.ipo_id == ipo_id))


def application_rows(db: Session, user_id: int):
    return db.execute(select(IpoApplication, Ipo).join(Ipo, Ipo.id == IpoApplication.ipo_id)
                      .where(IpoApplication.user_id == user_id).order_by(IpoApplication.id.desc())).all()


def application_row(db: Session, user_id: int, app_id: int):
    return db.execute(select(IpoApplication, Ipo).join(Ipo, Ipo.id == IpoApplication.ipo_id)
                      .where(IpoApplication.id == app_id, IpoApplication.user_id == user_id)).first()


def open_applications(db: Session, ipo_id: int) -> List[IpoApplication]:
    return db.scalars(select(IpoApplication).where(IpoApplication.ipo_id == ipo_id, IpoApplication.status == IpoAppStatus.APPLIED)
                      .order_by(IpoApplication.id)).all()


def allotted_applications(db: Session, ipo_id: int) -> List[IpoApplication]:
    return db.scalars(select(IpoApplication).where(IpoApplication.ipo_id == ipo_id, IpoApplication.status == IpoAppStatus.ALLOTTED)
                      .order_by(IpoApplication.id)).all()


def instrument_for(db: Session, symbol: str) -> Optional[Instrument]:
    return db.scalar(select(Instrument).where(Instrument.symbol == symbol, Instrument.type == InstrumentType.STOCK))


def unfinished(db: Session):
    from app.models.enums import IpoStatus
    return db.scalars(select(Ipo).where(Ipo.status != IpoStatus.LISTED).order_by(Ipo.id)).all()


def listed_without_instrument(db: Session):
    from app.models.enums import IpoStatus
    ipos = db.scalars(select(Ipo).where(Ipo.status == IpoStatus.LISTED)).all()
    return [i for i in ipos if not instrument_for(db, i.symbol or f"IPO{i.id}")]
