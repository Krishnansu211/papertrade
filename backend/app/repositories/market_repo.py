from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Instrument, PriceSnapshot, Sector
from app.models.enums import InstrumentType


def rows_of_type(db: Session, typ: InstrumentType):
    """(Instrument, PriceSnapshot, sector name) for every active instrument of one type that has a price."""
    return db.execute(select(Instrument, PriceSnapshot, Sector.name)
                      .join(PriceSnapshot, PriceSnapshot.instrument_id == Instrument.id)
                      .outerjoin(Sector, Sector.id == Instrument.sector_id)
                      .where(Instrument.is_active.is_(True), Instrument.type == typ)).all()
