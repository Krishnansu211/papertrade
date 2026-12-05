import pytest
from sqlalchemy import select, func
from app.core.errors import AppError
from app.models import WalletLedger, User
from app.models.enums import LedgerType
from app.services import wallet_service

F = "/api/v1/funds"
ONB = {"dob": "1999-05-20", "pan": "ABCDE1234F", "risk_pref": "MODERATE"}


def kyc(c, h): assert c.post("/api/v1/profile/onboarding", json=ONB, headers=h).status_code == 200


def test_signup_balance(authed):
    c, h = authed
    b = c.get(f"{F}/balance", headers=h).json()
    assert b["cash_paise"] == 100_000_000 and b["cash_rupees"] == "1000000.00" and b["blocked_paise"] == 0


def test_money_movement_needs_kyc(authed):
    c, h = authed
    r = c.post(f"{F}/add", json={"amount": 100}, headers=h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "KYC_REQUIRED"
    assert c.post(f"{F}/withdraw", json={"amount": 100}, headers=h).status_code == 403


def test_add_and_withdraw(authed):
    c, h = authed; kyc(c, h)
    assert c.post(f"{F}/add", json={"amount": "5000.50"}, headers=h).json()["cash_paise"] == 100_000_000 + 500_050
    b = c.post(f"{F}/withdraw", json={"amount": 1000}, headers=h).json()
    assert b["cash_paise"] == 100_000_000 + 500_050 - 100_000


def test_cannot_overdraw(authed):
    c, h = authed; kyc(c, h)
    r = c.post(f"{F}/withdraw", json={"amount": 1_000_000.01}, headers=h)
    assert r.status_code == 400 and r.json()["error"]["code"] == "INSUFFICIENT_FUNDS"
    assert c.get(f"{F}/balance", headers=h).json()["cash_paise"] == 100_000_000     # unchanged
    assert c.get(f"{F}/ledger", headers=h).json()["total"] == 1                     # no ledger row for the failure


@pytest.mark.parametrize("amount", [0, -5, 10_000_001, "1.234", "abc"])
def test_invalid_amounts_rejected(authed, amount):
    c, h = authed; kyc(c, h)
    assert c.post(f"{F}/add", json={"amount": amount}, headers=h).status_code == 422


def test_ledger_newest_first_with_paging_and_filter(authed):
    c, h = authed; kyc(c, h)
    for amt in (10, 20, 30): c.post(f"{F}/add", json={"amount": amt}, headers=h)
    c.post(f"{F}/withdraw", json={"amount": 5}, headers=h)
    page = c.get(f"{F}/ledger?limit=2", headers=h).json()
    assert page["total"] == 5 and len(page["items"]) == 2
    assert page["items"][0]["entry_type"] == "WITHDRAW" and page["items"][0]["amount_paise"] == -500
    only = c.get(f"{F}/ledger?entry_type=WITHDRAW", headers=h).json()
    assert only["total"] == 1
    assert c.get(f"{F}/ledger?limit=1000", headers=h).status_code == 422


def test_ledger_always_adds_up_to_balance(authed):
    """The core invariant: sum of ledger amounts == cash balance, and balance_after tracks it."""
    c, h = authed; kyc(c, h)
    for op, amt in (("add", 250.75), ("withdraw", 99.99), ("add", 1), ("withdraw", 300)):
        c.post(f"{F}/{op}", json={"amount": amt}, headers=h)
    items = c.get(f"{F}/ledger?limit=100", headers=h).json()["items"]
    cash = c.get(f"{F}/balance", headers=h).json()["cash_paise"]
    assert sum(i["amount_paise"] for i in items) == cash
    assert items[0]["balance_after_paise"] == cash


def test_ledger_is_private_per_user(authed):
    c, h = authed
    other = c.post("/api/v1/auth/register", json={"full_name": "Other", "email": "o@example.com", "password": "secret123"}).json()
    h2 = {"Authorization": f"Bearer {other['access_token']}"}
    assert c.get(f"{F}/ledger", headers=h2).json()["total"] == 1


def test_service_debit_is_atomic_and_rolls_back(db, user):
    from app.models import Account
    db.add(Account(user_id=user.id, cash_paise=1000)); db.commit()
    wallet_service.debit(db, user.id, 400, LedgerType.BUY)
    with pytest.raises(AppError):
        wallet_service.debit(db, user.id, 700, LedgerType.BUY)
    db.rollback()                                              # caller rolls back the whole trade
    assert db.scalar(select(func.count()).select_from(WalletLedger)) == 0
    assert wallet_service.balance(db, user.id).cash_paise == 1000
