"""Shared helpers for tests that need prices set to exact values."""
from sqlalchemy import select
from app.models import Instrument, PriceSnapshot

ONB = {"dob": "1999-05-20", "pan": "ABCDE1234F", "risk_pref": "MODERATE"}


def set_price(client, symbol, rupees):
    with client.Session() as s:
        snap = s.scalar(select(PriceSnapshot).join(Instrument).where(Instrument.symbol == symbol))
        snap.ltp_paise = snap.prev_close_paise = round(rupees * 100)
        s.commit()


def second_user(client, email="other@example.com"):
    r = client.post("/api/v1/auth/register", json={"full_name": "Other User", "email": email, "password": "secret123"}).json()
    h = {"Authorization": f"Bearer {r['access_token']}"}
    client.post("/api/v1/profile/onboarding", json=ONB, headers=h)
    return h
