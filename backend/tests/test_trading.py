import pytest
from sqlalchemy import func, select
from app.core.errors import AppError
from app.models import Holding, Instrument, Order, PriceSnapshot, Trade, WalletLedger
from app.services import order_service

ONB = {"dob": "1999-05-20", "pan": "ABCDE1234F", "risk_pref": "MODERATE"}
O, F, P = "/api/v1/orders", "/api/v1/funds", "/api/v1/portfolio"


@pytest.fixture()
def trader(authed, seeded):
    c, h = authed
    assert c.post("/api/v1/profile/onboarding", json=ONB, headers=h).status_code == 200
    set_price(c, "TCS", 1000)
    return c, h


def set_price(c, symbol, rupees):
    with c.Session() as s:
        snap = s.scalar(select(PriceSnapshot).join(Instrument).where(Instrument.symbol == symbol))
        snap.ltp_paise = snap.prev_close_paise = round(rupees * 100)
        s.commit()


def match(c):
    with c.Session() as s:
        return order_service.match_pending(s)


def order(c, h, side="BUY", qty=10, symbol="TCS", **kw):
    return c.post(O, json={"symbol": symbol, "side": side, "qty": qty, **kw}, headers=h)


def cash(c, h): return c.get(f"{F}/balance", headers=h).json()["cash_paise"]
def holdings(c, h): return {i["symbol"]: i for i in c.get(f"{P}/holdings", headers=h).json()["items"]}


START = 100_000_000


def test_market_buy(trader):
    c, h = trader
    r = order(c, h, qty=10)                                         # 10 x Rs 1000 = Rs 10,000
    assert r.status_code == 201
    o = r.json()
    assert o["status"] == "EXECUTED" and o["avg_price_paise"] == 100_000 and o["value_paise"] == 1_000_000
    assert o["charges"]["total_paise"] == 2368 and o["charges"]["stamp_duty_paise"] == 150
    assert cash(c, h) == START - 1_000_000 - 2368
    assert holdings(c, h)["TCS"]["qty"] == 10 and holdings(c, h)["TCS"]["avg_price_paise"] == 100_000


def test_ledger_has_buy_and_charges_rows_and_adds_up(trader):
    c, h = trader
    order(c, h, qty=10); order(c, h, "SELL", qty=4)
    items = c.get(f"{F}/ledger?limit=100", headers=h).json()["items"]
    assert [i["entry_type"] for i in items][:4] == ["CHARGES", "SELL", "CHARGES", "BUY"]
    assert sum(i["amount_paise"] for i in items) == cash(c, h)       # the core invariant still holds


def test_average_price_is_weighted(trader):
    c, h = trader
    order(c, h, qty=10)                                              # 10 @ 1000
    set_price(c, "TCS", 1300); order(c, h, qty=10)                   # 10 @ 1300
    assert holdings(c, h)["TCS"]["qty"] == 20 and holdings(c, h)["TCS"]["avg_price_paise"] == 115_000


def test_sell_partial_then_all(trader):
    c, h = trader
    order(c, h, qty=10); before = cash(c, h)
    set_price(c, "TCS", 1100)
    s = order(c, h, "SELL", qty=4).json()
    assert s["status"] == "EXECUTED" and s["charges"]["stamp_duty_paise"] == 0
    assert cash(c, h) == before + 4 * 110_000 - s["charges"]["total_paise"]
    assert holdings(c, h)["TCS"]["qty"] == 6 and holdings(c, h)["TCS"]["avg_price_paise"] == 100_000   # 10 - 4 = 6, avg unchanged on sell
    order(c, h, "SELL", qty=6)
    assert "TCS" not in holdings(c, h)


def test_cannot_sell_what_you_do_not_hold(trader):
    c, h = trader
    r = order(c, h, "SELL", qty=1)
    assert r.status_code == 400 and r.json()["error"]["code"] == "INSUFFICIENT_HOLDINGS"
    order(c, h, qty=5)
    assert order(c, h, "SELL", qty=6).status_code == 400


def test_insufficient_funds_changes_nothing(trader):
    c, h = trader
    r = order(c, h, qty=2000)                                        # Rs 20 lakh > Rs 10 lakh
    assert r.status_code == 400 and r.json()["error"]["code"] == "INSUFFICIENT_FUNDS"
    assert cash(c, h) == START and holdings(c, h) == {}
    assert c.get(O, headers=h).json()["total"] == 0                  # no order row left behind


def test_limit_buy_below_market_waits_then_fills_at_market(trader):
    c, h = trader
    o = order(c, h, order_type="LIMIT", limit_price=950).json()      # market is 1000
    assert o["status"] == "PENDING" and cash(c, h) == START and holdings(c, h) == {}
    assert match(c) == 0                                             # price has not moved
    set_price(c, "TCS", 940)
    assert match(c) == 1
    done = c.get(f"{O}/{o['id']}", headers=h).json()
    assert done["status"] == "EXECUTED" and done["avg_price_paise"] == 94_000      # price improvement: fills at market, not at limit
    assert holdings(c, h)["TCS"]["qty"] == 10


def test_limit_buy_above_market_fills_immediately(trader):
    c, h = trader
    o = order(c, h, order_type="LIMIT", limit_price=1100).json()
    assert o["status"] == "EXECUTED" and o["avg_price_paise"] == 100_000


def test_limit_sell_waits_for_higher_price(trader):
    c, h = trader
    order(c, h, qty=10)
    o = order(c, h, "SELL", qty=10, order_type="LIMIT", limit_price=1200).json()
    assert o["status"] == "PENDING"
    set_price(c, "TCS", 1250); assert match(c) == 1
    assert c.get(f"{O}/{o['id']}", headers=h).json()["avg_price_paise"] == 125_000 and holdings(c, h) == {}


def test_pending_sells_cannot_oversell(trader):
    c, h = trader
    order(c, h, qty=10)
    assert order(c, h, "SELL", qty=6, order_type="LIMIT", limit_price=2000).status_code == 201
    r = order(c, h, "SELL", qty=6, order_type="LIMIT", limit_price=2100)
    assert r.status_code == 400 and "at most 4" in r.json()["error"]["message"]
    assert order(c, h, "SELL", qty=4, order_type="LIMIT", limit_price=2100).status_code == 201


def test_pending_buy_is_rejected_if_cash_is_gone_when_price_hits(trader):
    c, h = trader
    o = order(c, h, qty=500, order_type="LIMIT", limit_price=900).json()          # needs about Rs 4.5 lakh
    assert o["status"] == "PENDING"
    c.post(f"{F}/withdraw", json={"amount": 900_000}, headers=h)                  # spend the cash elsewhere
    set_price(c, "TCS", 890); match(c)
    done = c.get(f"{O}/{o['id']}", headers=h).json()
    assert done["status"] == "REJECTED" and "Not enough available cash" in done["reject_reason"]
    assert holdings(c, h) == {} and cash(c, h) == START - 90_000_000


def test_cancel_pending_only(trader):
    c, h = trader
    pend = order(c, h, order_type="LIMIT", limit_price=500).json()
    assert c.delete(f"{O}/{pend['id']}", headers=h).json()["status"] == "CANCELLED"
    set_price(c, "TCS", 400); assert match(c) == 0                               # cancelled orders never fill
    done = order(c, h).json()
    r = c.delete(f"{O}/{done['id']}", headers=h)
    assert r.status_code == 400 and r.json()["error"]["code"] == "NOT_CANCELLABLE"
    assert c.delete(f"{O}/9999", headers=h).status_code == 404


def test_orders_are_private(trader):
    c, h = trader
    o = order(c, h).json()
    other = c.post("/api/v1/auth/register", json={"full_name": "Other", "email": "o@example.com", "password": "secret123"}).json()
    h2 = {"Authorization": f"Bearer {other['access_token']}"}
    c.post("/api/v1/profile/onboarding", json=ONB, headers=h2)
    assert c.get(f"{O}/{o['id']}", headers=h2).status_code == 404
    assert c.delete(f"{O}/{o['id']}", headers=h2).status_code == 404
    assert c.get(O, headers=h2).json()["total"] == 0 and holdings(c, h2) == {}


def test_idempotency_key_prevents_double_orders(trader):
    c, h = trader
    hk = {**h, "Idempotency-Key": "abc-123"}
    a = c.post(O, json={"symbol": "TCS", "side": "BUY", "qty": 5}, headers=hk)
    b = c.post(O, json={"symbol": "TCS", "side": "BUY", "qty": 5}, headers=hk)
    assert a.json()["id"] == b.json()["id"]
    assert holdings(c, h)["TCS"]["qty"] == 5 and c.get(O, headers=h).json()["total"] == 1


def test_validation_and_access_rules(trader, client):
    c, h = trader
    assert c.post(O, json={"symbol": "TCS", "side": "BUY", "qty": 0}, headers=h).status_code == 422
    assert c.post(O, json={"symbol": "TCS", "side": "HOLD", "qty": 1}, headers=h).status_code == 422
    assert c.post(O, json={"symbol": "TCS", "side": "BUY", "qty": 1, "order_type": "LIMIT"}, headers=h).status_code == 422
    assert order(c, h, symbol="NIFTY50").json()["error"]["code"] == "NOT_TRADABLE"
    assert order(c, h, symbol="NOPE").status_code == 404
    assert order(c, h, qty=100_000, symbol="MARUTI").json()["error"]["code"] in ("ORDER_TOO_LARGE", "INSUFFICIENT_FUNDS")
    assert c.post(O, json={"symbol": "TCS", "side": "BUY", "qty": 1}).status_code == 401


def test_kyc_required_to_trade(authed, seeded):
    c, h = authed
    r = c.post(O, json={"symbol": "TCS", "side": "BUY", "qty": 1}, headers=h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "KYC_REQUIRED"


def test_market_hours_can_be_enforced(trader, monkeypatch):
    c, h = trader
    monkeypatch.setattr(order_service.settings, "ENFORCE_MARKET_HOURS", True)
    monkeypatch.setattr(order_service, "market_status", lambda: {"open": False})
    r = order(c, h)
    assert r.status_code == 400 and r.json()["error"]["code"] == "MARKET_CLOSED"
    pend_before = c.get(O, headers=h).json()["total"]
    assert pend_before == 0


def test_orders_list_and_status_filter(trader):
    c, h = trader
    order(c, h); order(c, h, order_type="LIMIT", limit_price=500)
    assert c.get(O, headers=h).json()["total"] == 2
    p = c.get(f"{O}?status=PENDING", headers=h).json()
    assert p["total"] == 1 and p["items"][0]["order_type"] == "LIMIT"
    assert c.get(f"{O}?status=BOGUS", headers=h).status_code == 422
    assert c.get(O, headers=h).json()["items"][0]["id"] > c.get(O, headers=h).json()["items"][1]["id"]     # newest first


def test_portfolio_pnl_and_summary(trader):
    c, h = trader
    order(c, h, qty=10)                                              # 10 @ 1000 -> invested Rs 10,000
    set_price(c, "TCS", 1100)
    t = holdings(c, h)["TCS"]
    assert t["invested_paise"] == 1_000_000 and t["current_paise"] == 1_100_000 and t["pnl_paise"] == 100_000 and t["pnl_pct"] == 10.0
    s = c.get(f"{P}/summary", headers=h).json()
    assert s["pnl_paise"] == 100_000 and s["holdings_count"] == 1
    assert s["total_value_paise"] == s["cash_paise"] + s["current_paise"]
    assert s["day_pnl_paise"] == 10 * (110_000 - 110_000)            # set_price resets prev close, so no day move


def test_estimate_endpoint_is_public(trader, client):
    r = client.get(f"{O}/estimate?symbol=TCS&side=BUY&qty=10")
    j = r.json()
    assert r.status_code == 200 and j["value_paise"] == 1_000_000 and j["total_paise"] == 1_002_368
    s = client.get(f"{O}/estimate?symbol=TCS&side=SELL&qty=10&price=1000").json()
    assert s["total_paise"] == 1_000_000 - 2218
    assert client.get(f"{O}/estimate?symbol=TCS&side=BUY&qty=0").status_code == 422


def test_failed_fill_rolls_back_cash_holdings_and_ledger(trader):
    """If anything inside a fill fails, nothing it did may survive."""
    c, h = trader
    pend = order(c, h, qty=5, order_type="LIMIT", limit_price=900).json()
    set_price(c, "TCS", 850)
    c.post(f"{F}/withdraw", json={"amount": 999_999}, headers=h)                  # leave Rs 1 only
    with c.Session() as s:
        before_led = s.scalar(select(func.count()).select_from(WalletLedger))
        order_service.match_pending(s)
        assert s.scalar(select(func.count()).select_from(WalletLedger)) == before_led   # no half-written ledger rows
        assert s.scalar(select(func.count()).select_from(Holding)) == 0
        assert s.scalar(select(func.count()).select_from(Trade)) == 0
    assert c.get(f"{O}/{pend['id']}", headers=h).json()["status"] == "REJECTED"
