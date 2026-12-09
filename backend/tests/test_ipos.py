import random
from datetime import date, timedelta
import pytest
from sqlalchemy import select
from app.models import Ipo, IpoApplication, Instrument, Holding, PriceSnapshot
from app.models.enums import IpoStatus
from app.services import ipo_lifecycle
from tests.helpers import ONB, second_user

I, F = "/api/v1/ipos", "/api/v1/funds"
START = 100_000_000
D = lambda n: date.today() + timedelta(days=n)


def make_ipo(c, open_off=0, close_off=2, allot_off=4, list_off=6, sub=0.5, lot=10, lo=90, hi=100, symbol="TESTIPO"):
    """An IPO whose dates are exactly what the test needs. Returns its id."""
    with c.Session() as s:
        status = IpoStatus.OPEN if open_off <= 0 <= close_off else IpoStatus.UPCOMING if open_off > 0 else IpoStatus.CLOSED
        ipo = Ipo(name="Test IPO Ltd", symbol=symbol, price_min_paise=lo * 100, price_max_paise=hi * 100, lot_size=lot,
                  issue_size_paise=10**10, open_date=D(open_off), close_date=D(close_off), allotment_date=D(allot_off),
                  listing_date=D(list_off), subscription_x=sub, status=status)
        s.add(ipo); s.commit()
        return ipo.id


def shift_to_past(c, ipo_id, days=20):
    """Pretend time passed: every date moves into the past, the status stays OPEN."""
    with c.Session() as s:
        ipo = s.get(Ipo, ipo_id)
        for f in ("open_date", "close_date", "allotment_date", "listing_date"): setattr(ipo, f, getattr(ipo, f) - timedelta(days=days))
        s.commit()


def advance(c, today=None):
    with c.Session() as s: return ipo_lifecycle.advance(s, today)


@pytest.fixture()
def trader(authed, seeded):
    c, h = authed
    c.post("/api/v1/profile/onboarding", json=ONB, headers=h)
    return c, h


def bal(c, h): return c.get(f"{F}/balance", headers=h).json()
def apply(c, h, ipo_id, lots=3): return c.post(f"{I}/{ipo_id}/apply", json={"lots": lots}, headers=h)


def test_list_and_detail(trader):
    c, _ = trader
    r = c.get(I).json()
    assert r["total"] == 6 and r["items"][0]["status"] == "OPEN"                        # open IPOs come first
    assert [i["status"] for i in r["items"]] == sorted((i["status"] for i in r["items"]), key=["OPEN", "UPCOMING", "CLOSED", "ALLOTTED", "LISTED"].index)
    assert c.get(f"{I}?status=UPCOMING").json()["total"] == 2 and c.get(f"{I}?status=NOPE").status_code == 422
    one = r["items"][0]
    d = c.get(f"{I}/{one['id']}").json()
    assert d["min_investment_paise"] == d["lot_size"] * d["price_max_paise"] and d["max_lots"] >= 1
    assert c.get(f"{I}/9999").status_code == 404


def test_apply_blocks_money(trader):
    c, h = trader
    ipo = make_ipo(c)                                                   # 10 shares per lot, price Rs 100
    r = apply(c, h, ipo, lots=3)
    assert r.status_code == 201
    a = r.json()
    assert a["status"] == "APPLIED" and a["blocked_paise"] == 300_000 and a["price_paise"] == 10_000
    b = bal(c, h)
    assert b["cash_paise"] == START - 300_000 and b["blocked_paise"] == 300_000 and b["total_paise"] == START
    led = c.get(f"{F}/ledger", headers=h).json()["items"][0]
    assert led["entry_type"] == "IPO_BLOCK" and led["amount_paise"] == -300_000
    assert len(c.get(f"{I}/applications", headers=h).json()) == 1


def test_apply_rules(trader):
    c, h = trader
    open_id, upcoming, closed = make_ipo(c), make_ipo(c, 5, 7, 9, 11, symbol="UP"), make_ipo(c, -5, -3, -1, 2, symbol="CL")
    assert apply(c, h, upcoming).json()["error"]["code"] == "IPO_NOT_OPEN"
    assert apply(c, h, closed).json()["error"]["code"] == "IPO_NOT_OPEN"
    assert apply(c, h, 9999).status_code == 404
    assert c.post(f"{I}/{open_id}/apply", json={"lots": 0}, headers=h).status_code == 422
    big = apply(c, h, open_id, lots=500)                                # 500 lots x Rs 1,000 = Rs 5 lakh > Rs 2 lakh limit
    assert big.status_code == 400 and big.json()["error"]["code"] == "EXCEEDS_LIMIT"
    assert apply(c, h, open_id, 3).status_code == 201
    assert apply(c, h, open_id, 1).json()["error"]["code"] == "ALREADY_APPLIED"
    assert c.post(f"{I}/{open_id}/apply", json={"lots": 1}).status_code == 401
    assert bal(c, h)["blocked_paise"] == 300_000                        # failures blocked nothing extra


def test_apply_needs_kyc_and_cash(authed, seeded):
    c, h = authed
    ipo = make_ipo(c)
    assert apply(c, h, ipo).json()["error"]["code"] == "KYC_REQUIRED"
    c.post("/api/v1/profile/onboarding", json=ONB, headers=h)
    c.post(f"{F}/withdraw", json={"amount": 999_900}, headers=h)        # Rs 100 left
    r = apply(c, h, ipo, 1)                                             # needs Rs 1,000
    assert r.status_code == 400 and r.json()["error"]["code"] == "INSUFFICIENT_FUNDS"
    assert bal(c, h)["blocked_paise"] == 0 and c.get(f"{I}/applications", headers=h).json() == []     # no half-saved application


def test_cancel_releases_money_and_allows_reapply(trader):
    c, h = trader
    ipo = make_ipo(c)
    app_id = apply(c, h, ipo, 3).json()["id"]
    r = c.delete(f"{I}/applications/{app_id}", headers=h)
    assert r.json()["status"] == "CANCELLED" and r.json()["blocked_paise"] == 0
    b = bal(c, h)
    assert b["cash_paise"] == START and b["blocked_paise"] == 0
    led = c.get(f"{F}/ledger?limit=100", headers=h).json()["items"]
    assert led[0]["entry_type"] == "IPO_REFUND" and sum(i["amount_paise"] for i in led) == START
    assert c.delete(f"{I}/applications/{app_id}", headers=h).json()["error"]["code"] == "NOT_CANCELLABLE"
    again = apply(c, h, ipo, 2)
    assert again.status_code == 201 and again.json()["id"] == app_id and bal(c, h)["blocked_paise"] == 200_000


def test_cancel_after_close_and_privacy(trader):
    c, h = trader
    ipo = make_ipo(c)
    app_id = apply(c, h, ipo).json()["id"]
    h2 = second_user(c)
    assert c.delete(f"{I}/applications/{app_id}", headers=h2).status_code == 404
    assert c.get(f"{I}/applications", headers=h2).json() == []
    shift_to_past(c, ipo)
    assert c.delete(f"{I}/applications/{app_id}", headers=h).json()["error"]["code"] == "NOT_CANCELLABLE"


def test_full_lifecycle_allotted_listed_and_tradable(trader):
    c, h = trader
    ipo = make_ipo(c, sub=0.5)                                          # undersubscribed: everyone gets everything
    apply(c, h, ipo, 3)
    shift_to_past(c, ipo)
    assert advance(c) == {"opened": 0, "closed": 1, "allotted": 1, "listed": 1}
    assert advance(c) == {"opened": 0, "closed": 0, "allotted": 0, "listed": 0}              # nothing happens twice
    b = bal(c, h)
    assert b["cash_paise"] == START - 300_000 and b["blocked_paise"] == 0                    # paid Rs 3,000 for 30 shares
    a = c.get(f"{I}/applications", headers=h).json()[0]
    assert a["status"] == "ALLOTTED" and a["allotted_qty"] == 30 and a["amount_paid_paise"] == 300_000 and a["ipo_status"] == "LISTED"
    stock = c.get("/api/v1/instruments/TESTIPO").json()
    d = c.get(f"{I}/{ipo}").json()
    assert stock["type"] == "STOCK" and stock["quote"]["ltp_paise"] == d["listing_price_paise"] and stock["quote"]["prev_close_paise"] == 10_000
    hold = c.get("/api/v1/portfolio/holdings", headers=h).json()["items"][0]
    assert hold["symbol"] == "TESTIPO" and hold["qty"] == 30 and hold["avg_price_paise"] == 10_000
    sell = c.post("/api/v1/orders", json={"symbol": "TESTIPO", "side": "SELL", "qty": 10}, headers=h)       # it trades like any stock
    assert sell.status_code == 201 and sell.json()["status"] == "EXECUTED"
    led = c.get(f"{F}/ledger?limit=100", headers=h).json()["items"]
    assert sum(i["amount_paise"] for i in led) == bal(c, h)["cash_paise"]
    titles = [n["title"] for n in c.get("/api/v1/notifications", headers=h).json()["items"]]
    assert any(t.startswith("IPO allotted") for t in titles) and any("is now listed" in t for t in titles)


@pytest.mark.parametrize("sub", [2, 50, 1000])
def test_oversubscribed_lottery_is_fair_repeatable_and_money_balances(trader, sub):
    c, h = trader
    ipo = make_ipo(c, sub=sub)
    app_id = apply(c, h, ipo, 3).json()["id"]
    shift_to_past(c, ipo); advance(c)
    won = random.Random(f"{ipo}:{app_id}").random() < 1 / sub           # the documented rule
    a = c.get(f"{I}/applications", headers=h).json()[0]
    b = bal(c, h)
    assert b["blocked_paise"] == 0
    if won:
        assert a["status"] == "ALLOTTED" and a["allotted_qty"] == 10 and a["amount_paid_paise"] == 100_000     # one lot only
        assert b["cash_paise"] == START - 100_000                                                              # the other 2 lots refunded
        assert c.get("/api/v1/portfolio/holdings", headers=h).json()["items"][0]["qty"] == 10
    else:
        assert a["status"] == "NOT_ALLOTTED" and b["cash_paise"] == START
        assert c.get("/api/v1/portfolio/holdings", headers=h).json()["items"] == []
    led = c.get(f"{F}/ledger?limit=100", headers=h).json()["items"]
    assert sum(i["amount_paise"] for i in led) == b["cash_paise"]


def test_lifecycle_catches_up_after_downtime_and_steps_through_dates(trader):
    c, h = trader
    ipo = make_ipo(c, 3, 5, 7, 9)                                       # upcoming
    assert advance(c, D(0))["opened"] == 0
    assert advance(c, D(3))["opened"] == 1 and c.get(f"{I}/{ipo}").json()["status"] == "OPEN"
    assert advance(c, D(6))["closed"] == 1 and c.get(f"{I}/{ipo}").json()["status"] == "CLOSED"
    assert advance(c, D(7))["allotted"] == 1 and c.get(f"{I}/{ipo}").json()["status"] == "ALLOTTED"
    other = make_ipo(c, 3, 5, 7, 9, symbol="LATE")
    assert advance(c, D(30))["listed"] >= 2          # one long gap: everything catches up (the seeded IPOs move too, so >=)
    assert {c.get(f"{I}/{ipo}").json()["status"], c.get(f"{I}/{other}").json()["status"]} == {"LISTED"}


def test_seeded_listed_ipos_become_tradable_stocks(seeded):
    advance(seeded)
    listed = [i for i in seeded.get(I).json()["items"] if i["status"] == "LISTED"]
    assert listed and all(seeded.get(f"/api/v1/instruments/{i['symbol']}").status_code == 200 for i in listed)


def test_listing_price_is_simulated_from_demand_but_never_overwritten(trader):
    c, _ = trader
    hot, cold = make_ipo(c, sub=80, symbol="HOT"), make_ipo(c, sub=0.5, symbol="COLD")
    for i in (hot, cold): shift_to_past(c, i)
    advance(c)
    assert c.get(f"{I}/{hot}").json()["listing_gain_pct"] > c.get(f"{I}/{cold}").json()["listing_gain_pct"]
    with c.Session() as s:
        keep = Ipo(name="Fixed", symbol="FIXED", price_min_paise=1000, price_max_paise=2000, lot_size=1, issue_size_paise=1, open_date=D(-9),
                   close_date=D(-8), allotment_date=D(-7), listing_date=D(-6), listing_price_paise=2500, status=IpoStatus.LISTED)
        s.add(keep); s.commit(); kid = keep.id
    advance(c)
    assert c.get(f"{I}/{kid}").json()["listing_price_paise"] == 2500
