import pytest
from app.services import alert_service, order_service
from tests.helpers import ONB, second_user, set_price

A, N, O = "/api/v1/alerts", "/api/v1/notifications", "/api/v1/orders"


@pytest.fixture()
def trader(authed, seeded):
    c, h = authed
    c.post("/api/v1/profile/onboarding", json=ONB, headers=h)
    set_price(c, "TCS", 1000)
    return c, h


def check(c):
    with c.Session() as s: return alert_service.check_alerts(s)


def test_create_and_list_alert(trader):
    c, h = trader
    r = c.post(A, json={"symbol": "TCS", "condition": "ABOVE", "target_price": 1100}, headers=h)
    assert r.status_code == 201
    a = r.json()
    assert a["status"] == "ACTIVE" and a["target_price_paise"] == 110_000 and a["current_price_paise"] == 100_000
    assert len(c.get(A, headers=h).json()) == 1 and c.get(f"{A}?status=TRIGGERED", headers=h).json() == []


def test_alert_must_be_in_the_future(trader):
    c, h = trader
    bad = c.post(A, json={"symbol": "TCS", "condition": "ABOVE", "target_price": 900}, headers=h)
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "ALERT_ALREADY_MET"
    assert c.post(A, json={"symbol": "TCS", "condition": "BELOW", "target_price": 1100}, headers=h).status_code == 400
    assert c.post(A, json={"symbol": "NOPE", "condition": "ABOVE", "target_price": 1}, headers=h).status_code == 404
    assert c.post(A, json={"symbol": "TCS", "condition": "SIDEWAYS", "target_price": 5}, headers=h).status_code == 422


def test_alert_fires_once_and_notifies(trader):
    c, h = trader
    c.post(A, json={"symbol": "TCS", "condition": "ABOVE", "target_price": 1100}, headers=h)
    assert check(c) == 0                                     # price has not moved
    set_price(c, "TCS", 1105)
    assert check(c) == 1 and check(c) == 0                   # fires once, never again
    a = c.get(A, headers=h).json()[0]
    assert a["status"] == "TRIGGERED" and a["triggered_at"]
    n = c.get(N, headers=h).json()
    assert n["unread"] == 1 and n["items"][0]["kind"] == "ALERT" and "TCS" in n["items"][0]["title"]


def test_below_alert_and_cancel(trader):
    c, h = trader
    keep = c.post(A, json={"symbol": "TCS", "condition": "BELOW", "target_price": 900}, headers=h).json()
    gone = c.post(A, json={"symbol": "TCS", "condition": "BELOW", "target_price": 950}, headers=h).json()
    assert c.delete(f"{A}/{gone['id']}", headers=h).json()["status"] == "CANCELLED"
    set_price(c, "TCS", 880)
    assert check(c) == 1                                     # only the one that was not cancelled
    assert c.delete(f"{A}/{keep['id']}", headers=h).json()["error"]["code"] == "NOT_CANCELLABLE"
    assert c.delete(f"{A}/9999", headers=h).status_code == 404


def test_alert_limit_and_privacy(trader):
    c, h = trader
    for i in range(20): assert c.post(A, json={"symbol": "TCS", "condition": "ABOVE", "target_price": 1100 + i}, headers=h).status_code == 201
    assert c.post(A, json={"symbol": "TCS", "condition": "ABOVE", "target_price": 5000}, headers=h).json()["error"]["code"] == "TOO_MANY_ALERTS"
    h2 = second_user(c)
    first = c.get(A, headers=h).json()[0]["id"]
    assert c.get(A, headers=h2).json() == [] and c.delete(f"{A}/{first}", headers=h2).status_code == 404


def test_trade_creates_notification(trader):
    c, h = trader
    c.post(O, json={"symbol": "TCS", "side": "BUY", "qty": 2}, headers=h)
    n = c.get(N, headers=h).json()
    assert n["total"] == 1 and n["items"][0]["kind"] == "ORDER" and n["items"][0]["title"].startswith("Order executed: BUY 2 TCS")
    assert n["items"][0]["read"] is False


def test_rejected_order_creates_notification(trader):
    c, h = trader
    c.post(O, json={"symbol": "TCS", "side": "BUY", "qty": 500, "order_type": "LIMIT", "limit_price": 900}, headers=h)
    c.post("/api/v1/funds/withdraw", json={"amount": 900_000}, headers=h)
    set_price(c, "TCS", 890)
    with c.Session() as s: order_service.match_pending(s)
    titles = [i["title"] for i in c.get(N, headers=h).json()["items"]]
    assert any(t.startswith("Order rejected") for t in titles)


def test_mark_read_and_read_all(trader):
    c, h = trader
    for q in (1, 2, 3): c.post(O, json={"symbol": "TCS", "side": "BUY", "qty": q}, headers=h)
    page = c.get(N, headers=h).json()
    assert page["unread"] == 3 and page["items"][0]["id"] > page["items"][1]["id"]      # newest first
    first = page["items"][0]["id"]
    assert c.post(f"{N}/{first}/read", headers=h).json() == {"ok": True}
    assert c.get(N, headers=h).json()["unread"] == 2
    assert len(c.get(f"{N}?unread_only=true", headers=h).json()["items"]) == 2
    assert c.post(f"{N}/read-all", headers=h).json() == {"marked": 2}
    assert c.get(N, headers=h).json()["unread"] == 0 and c.get(N, headers=h).json()["total"] == 3
    assert c.get(f"{N}?limit=1&offset=1", headers=h).json()["items"][0]["id"] == page["items"][1]["id"]


def test_notifications_are_private(trader):
    c, h = trader
    c.post(O, json={"symbol": "TCS", "side": "BUY", "qty": 1}, headers=h)
    nid = c.get(N, headers=h).json()["items"][0]["id"]
    h2 = second_user(c)
    assert c.get(N, headers=h2).json()["total"] == 0
    assert c.post(f"{N}/{nid}/read", headers=h2).status_code == 404
    assert c.get(N).status_code == 401
