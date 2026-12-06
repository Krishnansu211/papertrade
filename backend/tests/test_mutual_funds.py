from datetime import date, timedelta
from decimal import Decimal
import httpx
import pytest
from sqlalchemy import func, select
from app.models import MfHolding, MfNav, MfOrder, MfScheme, MfSip, WalletLedger
from app.models.enums import MfCategory, MfPlan, SipStatus
from app.providers.nav import MfApiProvider, NavProvider, SimulatedNavProvider
from app.services import mf_nav_service, sip_service
from tests.helpers import ONB, second_user

M, F = "/api/v1/mutual-funds", "/api/v1/funds"
CODE = 100822
START = 100_000_000


class FakeNav(NavProvider):
    """NAV is a plain number we control. History rises 0.1 per day going forward."""
    name = "fake"
    def __init__(self): self.nav, self.calls, self.fail, self.offset = Decimal("100.0000"), 0, False, 0
    def latest(self, code):
        self.calls += 1
        if self.fail: raise RuntimeError("mfapi down")
        return date.today() + timedelta(days=self.offset), self.nav        # a new NAV always comes with a new date
    def history(self, code, days):
        self.calls += 1
        if self.fail: raise RuntimeError("mfapi down")
        return [(date.today() - timedelta(days=k), self.nav - Decimal("0.1") * k) for k in range(days, -1, -1)]


@pytest.fixture()
def nav(monkeypatch):
    fake = FakeNav()
    mf_nav_service._last_refresh.clear()
    monkeypatch.setattr(mf_nav_service, "get_nav_provider", lambda: fake)
    monkeypatch.setattr("app.services.mf_service.get_nav_provider", lambda: fake)
    return fake


@pytest.fixture()
def trader(authed, seeded, nav):
    c, h = authed
    c.post("/api/v1/profile/onboarding", json=ONB, headers=h)
    return c, h


def cash(c, h): return c.get(f"{F}/balance", headers=h).json()["cash_paise"]
def new_nav(c, fake, value):
    fake.nav = Decimal(value); fake.offset += 1
    with c.Session() as s: mf_nav_service.refresh_scheme(s, CODE, force=True)


def test_catalog_lists_funds_with_nav(trader):
    c, _ = trader
    c.get(f"{M}/{CODE}")                                               # first view fetches and stores NAVs
    r = c.get(M).json()
    f = next(i for i in r["items"] if i["scheme_code"] == CODE)
    assert r["total"] >= 1 and Decimal(f["nav"]) == Decimal("100.0000") and f["change_pct"] is not None
    assert c.get(f"{M}?category=DEBT").json()["total"] == 0 and c.get(f"{M}?q=nifty").json()["total"] == 1
    assert c.get(f"{M}?category=NOPE").status_code == 422


def test_detail_has_returns_from_history(trader):
    c, _ = trader
    d = c.get(f"{M}/{CODE}").json()
    assert d["nav_source"] == "fake" and d["returns_pct"]["1m"] == pytest.approx(3.0, abs=0.1)        # nav 100 vs 97 a month ago
    assert d["returns_pct"]["1y"] is not None
    assert c.get(f"{M}/999999").status_code == 404
    pts = c.get(f"{M}/{CODE}/nav?days=30").json()
    assert 25 <= len(pts) <= 31 and pts[0]["date"] < pts[-1]["date"]


def test_buy_units_cash_ledger_and_holding(trader):
    c, h = trader
    r = c.post(f"{M}/{CODE}/buy", json={"amount": 5000}, headers=h)
    assert r.status_code == 201
    o = r.json()
    assert o["status"] == "COMPLETED" and Decimal(o["units"]) == Decimal("50.0000") and Decimal(o["nav_used"]) == Decimal("100.0000")
    assert cash(c, h) == START - 500_000
    hold = c.get(f"{M}/holdings", headers=h).json()
    assert hold["invested_paise"] == 500_000 and hold["current_paise"] == 500_000 and Decimal(hold["items"][0]["avg_nav"]) == Decimal("100.0000")
    led = c.get(f"{F}/ledger?limit=100", headers=h).json()["items"]
    assert led[0]["entry_type"] == "MF_BUY" and sum(i["amount_paise"] for i in led) == cash(c, h)


def test_units_are_rounded_down_and_tiny_amounts_rejected(trader, nav):
    c, h = trader
    nav.nav = Decimal("33.3333")
    r = c.post(f"{M}/{CODE}/buy", json={"amount": 100}, headers=h).json()
    assert Decimal(r["units"]) == Decimal("3.0000")                      # 100 / 33.3333 = 3.00000300... rounded DOWN
    assert c.post(f"{M}/{CODE}/buy", json={"amount": 50}, headers=h).status_code == 422                      # below Rs 100 minimum


def test_pnl_follows_nav(trader, nav):
    c, h = trader
    c.post(f"{M}/{CODE}/buy", json={"amount": 5000}, headers=h)
    new_nav(c, nav, "110.0000")
    item = c.get(f"{M}/holdings", headers=h).json()["items"][0]
    assert item["current_paise"] == 550_000 and item["pnl_paise"] == 50_000 and item["pnl_pct"] == 10.0


def test_average_nav_across_two_buys(trader, nav):
    c, h = trader
    c.post(f"{M}/{CODE}/buy", json={"amount": 5000}, headers=h)          # 50 units @ 100
    new_nav(c, nav, "125.0000")
    c.post(f"{M}/{CODE}/buy", json={"amount": 5000}, headers=h)          # 40 units @ 125
    i = c.get(f"{M}/holdings", headers=h).json()["items"][0]
    assert Decimal(i["units"]) == Decimal("90.0000") and Decimal(i["avg_nav"]) == Decimal("111.1111")        # 10000 / 90


def test_insufficient_funds_changes_nothing(trader):
    c, h = trader
    r = c.post(f"{M}/{CODE}/buy", json={"amount": 2_000_000}, headers=h)
    assert r.status_code == 400 and r.json()["error"]["code"] == "INSUFFICIENT_FUNDS"
    assert cash(c, h) == START and c.get(f"{M}/orders", headers=h).json()["total"] == 0 and c.get(f"{M}/holdings", headers=h).json()["items"] == []


def test_redeem_units_amount_and_all(trader, nav):
    c, h = trader
    c.post(f"{M}/{CODE}/buy", json={"amount": 10_000}, headers=h)        # 100 units
    new_nav(c, nav, "120.0000")
    a = c.post(f"{M}/{CODE}/redeem", json={"units": "25"}, headers=h).json()
    assert a["kind"] == "REDEEM" and a["amount_paise"] == 300_000 and cash(c, h) == START - 1_000_000 + 300_000
    b = c.post(f"{M}/{CODE}/redeem", json={"amount": 600}, headers=h).json()           # needs 5 units
    assert Decimal(b["units"]) == Decimal("5.0000") and b["amount_paise"] == 60_000
    i = c.get(f"{M}/holdings", headers=h).json()["items"][0]
    assert Decimal(i["units"]) == Decimal("70.0000") and i["invested_paise"] == 700_000          # cost basis shrinks in proportion
    z = c.post(f"{M}/{CODE}/redeem", json={"all": True}, headers=h).json()
    assert z["amount_paise"] == 840_000 and c.get(f"{M}/holdings", headers=h).json()["items"] == []
    led = c.get(f"{F}/ledger?limit=100", headers=h).json()["items"]
    assert sum(x["amount_paise"] for x in led) == cash(c, h)


def test_cannot_redeem_more_than_held(trader):
    c, h = trader
    assert c.post(f"{M}/{CODE}/redeem", json={"all": True}, headers=h).json()["error"]["code"] == "INSUFFICIENT_UNITS"
    c.post(f"{M}/{CODE}/buy", json={"amount": 1000}, headers=h)          # 10 units
    assert c.post(f"{M}/{CODE}/redeem", json={"units": "10.0001"}, headers=h).json()["error"]["code"] == "INSUFFICIENT_UNITS"
    assert c.post(f"{M}/{CODE}/redeem", json={"amount": 5000}, headers=h).status_code == 400
    assert c.post(f"{M}/{CODE}/redeem", json={}, headers=h).status_code == 422                    # must choose one
    assert c.post(f"{M}/{CODE}/redeem", json={"units": "1", "all": True}, headers=h).status_code == 422


def test_access_rules_and_privacy(authed, seeded, nav):
    c, h = authed
    r = c.post(f"{M}/{CODE}/buy", json={"amount": 500}, headers=h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "KYC_REQUIRED"
    assert c.post(f"{M}/{CODE}/buy", json={"amount": 500}).status_code == 401
    c.post("/api/v1/profile/onboarding", json=ONB, headers=h)
    c.post(f"{M}/{CODE}/buy", json={"amount": 500}, headers=h)
    h2 = second_user(c)
    assert c.get(f"{M}/holdings", headers=h2).json()["items"] == [] and c.get(f"{M}/orders", headers=h2).json()["total"] == 0


def test_nav_unavailable_is_reported_not_faked(trader, nav):
    c, h = trader
    nav.fail = True
    r = c.post(f"{M}/{CODE}/buy", json={"amount": 500}, headers=h)
    assert r.status_code == 503 and r.json()["error"]["code"] == "NAV_UNAVAILABLE"
    assert cash(c, h) == START


def test_stored_nav_survives_provider_outage(trader, nav):
    c, h = trader
    c.get(f"{M}/{CODE}")                                                # NAVs stored while the provider works
    nav.fail = True
    assert c.post(f"{M}/{CODE}/buy", json={"amount": 1000}, headers=h).status_code == 201          # uses the stored NAV


def test_nav_fetch_is_throttled(trader, nav):
    c, _ = trader
    c.get(f"{M}/{CODE}"); calls = nav.calls
    c.get(f"{M}/{CODE}"); c.get(f"{M}/{CODE}")
    assert nav.calls == calls                                           # not fetched again within the hour


# ---------------------------------------------------------------- SIP
def fund_sips(c, h): return c.get(f"{M}/sips", headers=h).json()


def run_sips(c, today):
    with c.Session() as s: return sip_service.run_due(s, today)


def test_sip_dates():
    from app.models.enums import SipFrequency as Fq
    n = sip_service.next_on_or_after
    assert n(Fq.MONTHLY, 10, date(2026, 12, 7)) == date(2026, 12, 10)
    assert n(Fq.MONTHLY, 10, date(2026, 12, 10)) == date(2026, 12, 10)        # today counts
    assert n(Fq.MONTHLY, 5, date(2026, 12, 7)) == date(2027, 1, 5)
    assert n(Fq.MONTHLY, 5, date(2026, 12, 31)) == date(2027, 1, 5)
    assert n(Fq.WEEKLY, 3, date(2026, 12, 7)) == date(2026, 12, 9)           # Monday -> Wednesday
    assert n(Fq.WEEKLY, 1, date(2026, 12, 7)) == date(2026, 12, 7)


def test_create_list_pause_resume_cancel_sip(trader):
    c, h = trader
    s = c.post(f"{M}/{CODE}/sip", json={"amount": 1000, "frequency": "MONTHLY", "day": 5}, headers=h)
    assert s.status_code == 201 and s.json()["status"] == "ACTIVE" and s.json()["next_run_date"] >= str(date.today())
    sid = s.json()["id"]
    assert c.patch(f"{M}/sips/{sid}", json={"status": "PAUSED"}, headers=h).json()["status"] == "PAUSED"
    assert c.patch(f"{M}/sips/{sid}", json={"status": "ACTIVE"}, headers=h).json()["status"] == "ACTIVE"
    assert c.delete(f"{M}/sips/{sid}", headers=h).json()["status"] == "CANCELLED"
    assert fund_sips(c, h) == [] and c.delete(f"{M}/sips/{sid}", headers=h).status_code == 404


def test_sip_validation(trader):
    c, h = trader
    assert c.post(f"{M}/{CODE}/sip", json={"amount": 50, "day": 5}, headers=h).status_code == 422
    assert c.post(f"{M}/{CODE}/sip", json={"amount": 500, "day": 29}, headers=h).status_code == 422
    assert c.post(f"{M}/{CODE}/sip", json={"amount": 500, "frequency": "WEEKLY", "day": 9}, headers=h).status_code == 422
    assert c.post(f"{M}/{CODE}/sip", json={"amount": 500, "frequency": "DAILY", "day": 5}, headers=h).status_code == 422
    assert c.post(f"{M}/999999/sip", json={"amount": 500, "day": 5}, headers=h).status_code == 404


def test_due_sip_buys_units_once_and_moves_on(trader):
    c, h = trader
    c.post(f"{M}/{CODE}/sip", json={"amount": 2000, "day": 5}, headers=h)
    with c.Session() as s:
        sip = s.scalar(select(MfSip)); sip.next_run_date = date(2026, 12, 5); s.commit()
    assert run_sips(c, date(2026, 12, 4)) == {"done": 0, "failed": 0}                      # not due yet
    assert run_sips(c, date(2026, 12, 5)) == {"done": 1, "failed": 0}
    assert run_sips(c, date(2026, 12, 5)) == {"done": 0, "failed": 0}                      # already ran: never twice
    assert fund_sips(c, h)[0]["next_run_date"] == "2027-01-05"
    o = c.get(f"{M}/orders", headers=h).json()["items"][0]
    assert o["kind"] == "SIP" and o["status"] == "COMPLETED" and o["sip_id"] and o["amount_paise"] == 200_000
    assert cash(c, h) == START - 200_000
    assert c.get(f"{F}/ledger", headers=h).json()["items"][0]["entry_type"] == "SIP"


def test_missed_days_do_not_cause_catch_up_buying(trader):
    c, h = trader
    c.post(f"{M}/{CODE}/sip", json={"amount": 1000, "day": 5}, headers=h)
    with c.Session() as s:
        s.scalar(select(MfSip)).next_run_date = date(2026, 9, 5); s.commit()
    assert run_sips(c, date(2026, 12, 1))["done"] == 1                                      # app was off for 3 months: ONE buy
    assert cash(c, h) == START - 100_000 and fund_sips(c, h)[0]["next_run_date"] == "2026-12-05"


def test_sip_without_cash_fails_cleanly_and_continues(trader):
    c, h = trader
    c.post(f"{M}/{CODE}/sip", json={"amount": 5000, "day": 5}, headers=h)
    c.post(f"{F}/withdraw", json={"amount": 999_999}, headers=h)
    with c.Session() as s:
        s.scalar(select(MfSip)).next_run_date = date(2026, 12, 5); s.commit()
    assert run_sips(c, date(2026, 12, 5)) == {"done": 0, "failed": 1}
    o = c.get(f"{M}/orders", headers=h).json()["items"][0]
    assert o["status"] == "FAILED" and c.get(f"{M}/holdings", headers=h).json()["items"] == []
    s = fund_sips(c, h)[0]
    assert s["status"] == "ACTIVE" and s["next_run_date"] == "2027-01-05"                    # still active, tries next month
    titles = [n["title"] for n in c.get("/api/v1/notifications", headers=h).json()["items"]]
    assert any(t.startswith("SIP failed") for t in titles)


def test_paused_sip_does_not_run(trader):
    c, h = trader
    sid = c.post(f"{M}/{CODE}/sip", json={"amount": 1000, "day": 5}, headers=h).json()["id"]
    with c.Session() as s:
        s.scalar(select(MfSip)).next_run_date = date(2026, 12, 5); s.commit()
    c.patch(f"{M}/sips/{sid}", json={"status": "PAUSED"}, headers=h)
    assert run_sips(c, date(2026, 12, 5))["done"] == 0


# ---------------------------------------------------------------- providers
def test_mfapi_provider_parses_documented_format(monkeypatch):
    p = MfApiProvider()
    data = {"data": [{"date": "05-12-2026", "nav": "101.2345"}, {"date": "04-12-2026", "nav": "100.5"}, {"date": "01-01-2020", "nav": "50"}]}
    monkeypatch.setattr(p, "_get", lambda path: data)
    assert p.latest(1) == (date(2026, 12, 5), Decimal("101.2345"))
    h = p.history(1, 365)
    assert [r[0] for r in h] == [date(2026, 12, 4), date(2026, 12, 5)]            # oldest first, old rows dropped
    monkeypatch.setattr(p, "_get", lambda path: {"data": []})
    with pytest.raises(RuntimeError): p.latest(1)


def test_simulated_nav_is_deterministic_and_weekday_only():
    p = SimulatedNavProvider()
    assert p.history(100822, 60) == p.history(100822, 60) and p.latest(100822) == p.history(100822, 60)[-1]
    assert all(d.weekday() < 5 for d, _ in p.history(100822, 60)) and p.latest(1)[1] != p.latest(2)[1]
