import pytest
from tests.helpers import second_user

W = "/api/v1/watchlists"


@pytest.fixture()
def wl(authed, seeded):
    return authed


def test_signup_creates_default_watchlist(wl):
    c, h = wl
    lists = c.get(W, headers=h).json()
    assert len(lists) == 1 and lists[0]["name"] == "My Watchlist" and lists[0]["items_count"] == 0


def test_add_items_with_live_quotes_and_idempotence(wl):
    c, h = wl
    assert c.put(f"{W}/default/items/TCS", headers=h).json()["items_count"] == 1
    assert c.put(f"{W}/default/items/tcs", headers=h).json()["items_count"] == 1        # twice, any case: still one
    c.put(f"{W}/default/items/NIFTY50", headers=h)                                      # indices can be watched too
    r = c.get(f"{W}/default/items", headers=h).json()
    assert {i["symbol"] for i in r["items"]} == {"TCS", "NIFTY50"} and r["watchlist"]["items_count"] == 2
    assert all(i["quote"]["ltp_paise"] > 0 for i in r["items"])


def test_remove_item_and_removing_missing_is_fine(wl):
    c, h = wl
    c.put(f"{W}/default/items/TCS", headers=h)
    assert c.delete(f"{W}/default/items/TCS", headers=h).json()["items_count"] == 0
    assert c.delete(f"{W}/default/items/TCS", headers=h).status_code == 200
    assert c.delete(f"{W}/default/items/NOPE", headers=h).status_code == 200


def test_unknown_symbol_rejected(wl):
    c, h = wl
    r = c.put(f"{W}/default/items/NOPE", headers=h)
    assert r.status_code == 404 and r.json()["error"]["code"] == "INSTRUMENT_NOT_FOUND"


def test_create_rename_delete_rules(wl):
    c, h = wl
    new = c.post(W, json={"name": "  Banks  "}, headers=h)
    assert new.status_code == 201 and new.json()["name"] == "Banks"
    assert c.post(W, json={"name": "banks"}, headers=h).json()["error"]["code"] == "NAME_TAKEN"      # case-insensitive
    assert c.post(W, json={"name": "   "}, headers=h).status_code == 422
    wid = new.json()["id"]
    assert c.patch(f"{W}/{wid}", json={"name": "Big Banks"}, headers=h).json()["name"] == "Big Banks"
    c.put(f"{W}/{wid}/items/SBIN", headers=h)
    assert c.delete(f"{W}/{wid}", headers=h).json() == {"ok": True}
    assert c.get(f"{W}/{wid}/items", headers=h).status_code == 404
    last = c.delete(f"{W}/default", headers=h)
    assert last.status_code == 409 and last.json()["error"]["code"] == "LAST_WATCHLIST"


def test_limits(wl):
    c, h = wl
    for i in range(9): assert c.post(W, json={"name": f"List {i}"}, headers=h).status_code == 201
    assert c.post(W, json={"name": "One too many"}, headers=h).json()["error"]["code"] == "TOO_MANY_WATCHLISTS"


def test_watchlists_are_private(wl):
    c, h = wl
    c.put(f"{W}/default/items/TCS", headers=h)
    wid = c.get(W, headers=h).json()[0]["id"]
    h2 = second_user(c)
    assert c.get(f"{W}/{wid}/items", headers=h2).status_code == 404
    assert c.put(f"{W}/{wid}/items/INFY", headers=h2).status_code == 404
    assert c.delete(f"{W}/{wid}", headers=h2).status_code == 404
    assert c.get(f"{W}/default/items", headers=h2).json()["items"] == []
    assert c.get(W).status_code == 401
