from sqlalchemy import select, func
from app.models import Instrument, PriceSnapshot, Sector, Ipo, IndexConstituent, MfScheme
from app.models.enums import InstrumentType, IpoStatus
from app.seed.run import run_all


def counts(db):
    return [db.scalar(select(func.count()).select_from(m)) for m in (Instrument, PriceSnapshot, Sector, Ipo, IndexConstituent, MfScheme)]


def test_seed_loads_expected_data(db):
    run_all(db)
    n_ins, n_snap, n_sec, n_ipo, n_idx, n_mf = counts(db)
    assert n_ins == 28 and n_snap == 28          # 20 stocks + 3 indices + 5 ETFs
    assert n_ipo == 6 and n_mf >= 1 and n_idx == 45
    assert db.scalar(select(func.count()).select_from(Instrument).where(Instrument.type == InstrumentType.ETF)) == 5


def test_seed_is_idempotent(db):
    run_all(db); first = counts(db)
    run_all(db)
    assert counts(db) == first


def test_ipos_cover_each_stage(db):
    run_all(db)
    stages = {i.status for i in db.scalars(select(Ipo))}
    assert {IpoStatus.OPEN, IpoStatus.UPCOMING, IpoStatus.LISTED} <= stages
