from sqlalchemy import select, func
from app.models import User, Profile, Account, WalletLedger, Watchlist, RefreshToken
from app.models.enums import UserStatus

REG = {"full_name": "Krishnansu K", "email": "Krish@Example.com", "password": "secret123", "phone": "9876543210"}
URL = "/api/v1/auth"


def register(client, **over):
    return client.post(f"{URL}/register", json={**REG, **over})


def auth(tokens): return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_register_creates_everything(client):
    r = register(client)
    assert r.status_code == 201
    t = r.json()
    me = client.get(f"{URL}/me", headers=auth(t)).json()
    assert me["email"] == "krish@example.com"                 # stored lowercase
    assert me["client_id"].startswith("PT") and len(me["client_id"]) == 8
    assert me["cash_paise"] == 100_000_000 and me["cash_rupees"] == "1000000.00"
    assert me["kyc_status"] == "PENDING" and me["onboarding_done"] is False


def test_register_writes_ledger_profile_watchlist(client):
    from app.core.db import get_db
    from app.main import app
    register(client)
    db = next(app.dependency_overrides[get_db]())
    count = lambda m: db.scalar(select(func.count()).select_from(m))
    assert [count(m) for m in (User, Profile, Account, WalletLedger, Watchlist)] == [1, 1, 1, 1, 1]
    led = db.scalar(select(WalletLedger))
    assert led.amount_paise == led.balance_after_paise == 100_000_000


def test_passwords_are_hashed(client):
    from app.core.db import get_db
    from app.main import app
    register(client)
    db = next(app.dependency_overrides[get_db]())
    assert db.scalar(select(User)).password_hash.startswith("$2")


def test_duplicate_email_rejected_case_insensitive(client):
    register(client)
    r = register(client, email="KRISH@example.com", phone="9123456780")
    assert r.status_code == 409 and r.json()["error"]["code"] == "EMAIL_TAKEN"


def test_validation_errors(client):
    assert register(client, password="short1").status_code == 422
    assert register(client, password="onlyletters").status_code == 422
    assert register(client, email="not-an-email").status_code == 422
    assert register(client, phone="12345").status_code == 422
    assert register(client).status_code == 201


def test_login_and_wrong_password(client):
    register(client)
    ok = client.post(f"{URL}/login", json={"email": "krish@example.com", "password": "secret123"})
    assert ok.status_code == 200 and ok.json()["token_type"] == "bearer"
    bad = client.post(f"{URL}/login", json={"email": "krish@example.com", "password": "wrong-pass1"})
    unknown = client.post(f"{URL}/login", json={"email": "nobody@example.com", "password": "secret123"})
    assert bad.status_code == unknown.status_code == 401
    assert bad.json() == unknown.json()                       # no hint about which part was wrong


def test_me_requires_valid_token(client):
    assert client.get(f"{URL}/me").status_code == 401
    assert client.get(f"{URL}/me", headers={"Authorization": "Bearer garbage"}).json()["error"]["code"] == "INVALID_TOKEN"


def test_refresh_rotates_token(client):
    t = register(client).json()
    r = client.post(f"{URL}/refresh", json={"refresh_token": t["refresh_token"]})
    assert r.status_code == 200 and r.json()["refresh_token"] != t["refresh_token"]
    again = client.post(f"{URL}/refresh", json={"refresh_token": t["refresh_token"]})   # old one is dead
    assert again.status_code == 401 and again.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"


def test_logout_revokes_refresh_token(client):
    t = register(client).json()
    assert client.post(f"{URL}/logout", json={"refresh_token": t["refresh_token"]}).json() == {"ok": True}
    assert client.post(f"{URL}/refresh", json={"refresh_token": t["refresh_token"]}).status_code == 401


def test_blocked_user_cannot_login(client):
    from app.core.db import get_db
    from app.main import app
    register(client)
    db = next(app.dependency_overrides[get_db]())
    u = db.scalar(select(User)); u.status = UserStatus.BLOCKED; db.commit()
    r = client.post(f"{URL}/login", json={"email": "krish@example.com", "password": "secret123"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "ACCOUNT_BLOCKED"
