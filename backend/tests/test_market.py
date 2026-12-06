from datetime import date, datetime
import pytest
from sqlalchemy import select
from app.core import market_hours as mh
from app.models import Instrument, PriceSnapshot

M = "/api/v1/market"
at = lambda y, mo, d, h, mi: datetime(y, mo, d, h, mi, tzinfo=mh.IST)


# 2026-12-07 is a Monday
def test_open_during_market_hours():
    s = mh.market_status(at(2026, 12, 7, 10, 0))
    assert s["open"] and s["session"] == "OPEN" and s["closes_at_ist"].startswith("2026-12-07T15:30") and s["next_open_ist"] is None


def test_pre_open_and_boundaries():
    assert mh.market_status(at(2026, 12, 7, 9, 5))["session"] == "PRE_OPEN"
    assert mh.market_status(at(2026, 12, 7, 9, 15))["session"] == "OPEN"
    assert mh.market_status(at(2026, 12, 7, 15, 29))["session"] == "OPEN"
    assert mh.market_status(at(2026, 12, 7, 15, 30))["session"] == "CLOSED"


def test_after_close_next_open_is_tomorrow_and_weekend_skips_to_monday():
    assert mh.market_status(at(2026, 12, 7, 16, 0))["next_open_ist"].startswith("2026-12-08T09:15")
    assert mh.market_status(at(2026, 12, 4, 16, 0))["next_open_ist"].startswith("2026-12-07T09:15")   # Friday evening
    sat = mh.market_status(at(2026, 12, 5, 11, 0))
    assert not sat["open"] and sat["next_open_ist"].startswith("2026-12-07T09:15")
    assert mh.market_status(at(2026, 12, 7, 8, 0))["next_open_ist"].startswith("2026-12-07T09:15")    # before open, same day


def test_holidays_are_respected(monkeypatch):
    monkeypatch.setattr(mh, "HOLIDAYS", {date(2026, 12, 8)})
    assert not mh.market_status(at(2026, 12, 8, 11, 0))["open"]
    assert mh.market_status(at(2026, 12, 7, 16, 0))["next_open_ist"].startswith("2026-12-09T09:15")


def set_move(client, symbol, pct, volume=None):
    with client.Session() as s:
        snap = s.scalar(select(PriceSnapshot).join(Instrument).where(Instrument.symbol == symbol))
        snap.ltp_paise = round(snap.prev_close_paise * (1 + pct / 100))
        if volume is not None: snap.volume = volume
        s.commit()


def test_status_endpoint(client):
    r = client.get(f"{M}/status").json()
    assert r["session"] in ("OPEN", "PRE_OPEN", "CLOSED") and "now_ist" in r


def test_indices_in_fixed_order(seeded):
    r = seeded.get(f"{M}/indices").json()
    assert [i["symbol"] for i in r] == ["NIFTY50", "SENSEX", "BANKNIFTY"] and all(i["quote"] for i in r)


def test_flat_market_has_no_gainers_or_losers(seeded):
    assert seeded.get(f"{M}/movers?kind=gainers").json() == []
    assert seeded.get(f"{M}/movers?kind=losers").json() == []
    b = seeded.get(f"{M}/breadth").json()
    assert b == {"advancers": 0, "decliners": 0, "unchanged": 20}


def test_gainers_losers_active(seeded):
    set_move(seeded, "TCS", 5, volume=100); set_move(seeded, "INFY", 2, volume=900); set_move(seeded, "SBIN", -3, volume=500)
    g = seeded.get(f"{M}/movers?kind=gainers&limit=5").json()
    assert [i["symbol"] for i in g] == ["TCS", "INFY"] and g[0]["quote"]["change_pct"] == 5.0
    assert [i["symbol"] for i in seeded.get(f"{M}/movers?kind=losers").json()] == ["SBIN"]
    assert [i["symbol"] for i in seeded.get(f"{M}/movers?kind=active&limit=2").json()] == ["INFY", "SBIN"]
    assert len(seeded.get(f"{M}/movers?kind=gainers&limit=1").json()) == 1
    assert seeded.get(f"{M}/movers?kind=weird").status_code == 422
    assert seeded.get(f"{M}/movers?limit=99").status_code == 422
    assert seeded.get(f"{M}/breadth").json() == {"advancers": 2, "decliners": 1, "unchanged": 17}


def test_etf_movers_are_separate_from_stocks(seeded):
    set_move(seeded, "GOLDBEES", 1.5)
    r = seeded.get(f"{M}/movers?kind=gainers&type=ETF").json()
    assert [i["symbol"] for i in r] == ["GOLDBEES"]
    assert seeded.get(f"{M}/movers?kind=gainers&type=STOCK").json() == []


def test_sector_averages_and_tooltip(seeded):
    set_move(seeded, "TCS", 4); set_move(seeded, "INFY", 2); set_move(seeded, "WIPRO", 0); set_move(seeded, "HCLTECH", -2)
    secs = seeded.get(f"{M}/sectors").json()
    it = next(s for s in secs if s["sector"] == "Information Technology")
    assert it["stocks_count"] == 4 and it["avg_change_pct"] == 1.0           # (4 + 2 + 0 - 2) / 4
    assert it["advancers"] == 2 and it["decliners"] == 1
    assert [t["symbol"] for t in it["top"]] == ["TCS", "INFY", "WIPRO"]
    assert secs[0]["sector"] == "Information Technology"                       # best sector first
    assert [s["avg_change_pct"] for s in secs] == sorted((s["avg_change_pct"] for s in secs), reverse=True)


def test_overview_has_everything(seeded):
    set_move(seeded, "TCS", 1)
    o = seeded.get(f"{M}/overview").json()
    assert set(o) == {"status", "indices", "gainers", "losers", "active", "sectors", "breadth"}
    assert len(o["indices"]) == 3 and o["gainers"][0]["symbol"] == "TCS" and len(o["active"]) == 5
    assert sum(o["breadth"].values()) == 20
