import pytest
from datetime import date
from sqlalchemy.exc import IntegrityError, StatementError
from app.models import Account, Order, Holding, User, MfHolding, Ipo, IpoApplication, Base
from app.models.enums import Side, OrderType

EXPECTED = 30


def test_all_tables_exist():
    assert len(Base.metadata.tables) == EXPECTED


def _order(user, stock, **kw):
    base = dict(user_id=user.id, instrument_id=stock.id, side=Side.BUY, order_type=OrderType.MARKET, qty=1)
    return Order(**{**base, **kw})


def test_unique_email(db, user):
    db.add(User(email="a@b.com", password_hash="y"))
    with pytest.raises(IntegrityError): db.commit()


def test_foreign_keys_enforced(db):
    db.add(Account(user_id=999, cash_paise=0))
    with pytest.raises(IntegrityError): db.commit()


def test_cash_cannot_go_negative(db, user):
    db.add(Account(user_id=user.id, cash_paise=-1))
    with pytest.raises(IntegrityError): db.commit()


def test_invalid_enum_rejected(db, user, stock):
    db.add(_order(user, stock, side="HOLD"))
    with pytest.raises((LookupError, StatementError, IntegrityError)): db.commit()


def test_order_qty_must_be_positive(db, user, stock):
    db.add(_order(user, stock, qty=0))
    with pytest.raises(IntegrityError): db.commit()


def test_filled_qty_cannot_exceed_qty(db, user, stock):
    db.add(_order(user, stock, qty=5, filled_qty=6))
    with pytest.raises(IntegrityError): db.commit()


def test_idempotency_key_unique_per_user(db, user, stock):
    db.add(_order(user, stock, idempotency_key="k1")); db.commit()
    db.add(_order(user, stock, idempotency_key="k1"))
    with pytest.raises(IntegrityError): db.commit()


def test_one_holding_row_per_user_instrument(db, user, stock):
    db.add(Holding(user_id=user.id, instrument_id=stock.id, qty=1, avg_price_paise=100)); db.commit()
    db.add(Holding(user_id=user.id, instrument_id=stock.id, qty=2, avg_price_paise=100))
    with pytest.raises(IntegrityError): db.commit()


def test_ipo_price_band_validated(db):
    d = date.today()
    db.add(Ipo(name="X", price_min_paise=500, price_max_paise=400, lot_size=1, issue_size_paise=1,
               open_date=d, close_date=d, allotment_date=d, listing_date=d))
    with pytest.raises(IntegrityError): db.commit()


def test_one_ipo_application_per_user(db, user):
    d = date.today()
    ipo = Ipo(name="X", price_min_paise=1, price_max_paise=2, lot_size=1, issue_size_paise=1,
              open_date=d, close_date=d, allotment_date=d, listing_date=d); db.add(ipo); db.commit()
    db.add(IpoApplication(user_id=user.id, ipo_id=ipo.id, lots=1, bid_price_paise=2, blocked_paise=2)); db.commit()
    db.add(IpoApplication(user_id=user.id, ipo_id=ipo.id, lots=1, bid_price_paise=2, blocked_paise=2))
    with pytest.raises(IntegrityError): db.commit()
