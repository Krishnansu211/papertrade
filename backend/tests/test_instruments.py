from sqlalchemy import select, func
from app.models import PriceSnapshot, PriceCandle, Instrument
from app.models.enums import PriceSource
from app.providers.simulated import SimulatedProvider
from app.services import price_service

I = "/api/v1/instruments"


def test_list_all_and_filter_by_type(seeded):
    assert seeded.get(f"{I}?limit=100").json()["total"] == 28
    r = seeded.get(f"{I}?type=ETF").json()
    assert r["total"] == 5 and all(i["type"] == "ETF" for i in r["items"])
    both = seeded.get(f"{I}?type=ETF&type=INDEX").json()
    assert both["total"] == 8


def test_filter_sector_search_and_paging(seeded):
    banks = seeded.get(f"{I}?sector=banking").json()
    assert banks["total"] == 5 and {i["symbol"] for i in banks["items"]} >= {"HDFCBANK", "SBIN"}
    assert seeded.get(f"{I}?q=tata").json()["total"] == 2
    page = seeded.get(f"{I}?limit=5&offset=5").json()
    assert len(page["items"]) == 5 and page["total"] == 28
    assert seeded.get(f"{I}?limit=500").status_code == 422
    assert seeded.get(f"{I}?sort=nonsense").status_code == 422


def test_sort_by_price_and_change(seeded):
    with seeded.Session() as s:                                   # give two stocks different moves
        for sym, ltp in (("TCS", 330000), ("SBIN", 80000)):
            snap = s.scalar(select(PriceSnapshot).join(Instrument).where(Instrument.symbol == sym))
            snap.ltp_paise = ltp; s.commit()
    top = seeded.get(f"{I}?type=STOCK&sort=change_desc&limit=1").json()["items"][0]
    assert top["symbol"] == "TCS" and top["quote"]["change_pct"] > 0
    low = seeded.get(f"{I}?type=STOCK&sort=change_asc&limit=1").json()["items"][0]
    assert low["symbol"] == "SBIN" and low["quote"]["change_pct"] < 0
    assert seeded.get(f"{I}?type=STOCK&sort=price&limit=1").json()["items"][0]["symbol"] == "MARUTI"


def test_detail_and_404(seeded):
    d = seeded.get(f"{I}/tcs").json()                             # case-insensitive
    assert d["symbol"] == "TCS" and d["sector"] == "Information Technology" and d["quote"]["ltp"] == "3200.00"
    r = seeded.get(f"{I}/NOPE")
    assert r.status_code == 404 and r.json()["error"]["code"] == "INSTRUMENT_NOT_FOUND"


def test_search_ranks_exact_symbol_first_and_includes_all_types(seeded):
    hits = seeded.get(f"{I}/search?q=TCS").json()
    assert hits[0]["symbol"] == "TCS"
    nifty = {h["type"] for h in seeded.get(f"{I}/search?q=nifty").json()}
    assert {"INDEX", "ETF", "MF"} <= nifty                        # index, ETFs and the seeded UTI Nifty fund
    assert seeded.get(f"{I}/search?q=%25_").json() == []          # wildcard characters are neutralised
    assert seeded.get(f"{I}/search?q=").status_code == 422


def test_candles_generated_once_then_cached(seeded):
    r = seeded.get(f"{I}/RELIANCE/candles?days=30").json()
    assert len(r["candles"]) == 30 and r["candles"][0]["date"] < r["candles"][-1]["date"]
    c = r["candles"][-1]
    assert c["low_paise"] <= c["close_paise"] <= c["high_paise"]
    with seeded.Session() as s:
        n1 = s.scalar(select(func.count()).select_from(PriceCandle))
    seeded.get(f"{I}/RELIANCE/candles?days=30")
    with seeded.Session() as s:
        assert s.scalar(select(func.count()).select_from(PriceCandle)) == n1       # second call hit the cache
    assert seeded.get(f"{I}/RELIANCE/candles?interval=5m").status_code == 400
    assert seeded.get(f"{I}/NOPE/candles").status_code == 404


def test_refresh_prices_updates_snapshots(seeded):
    with seeded.Session() as s:
        before = {i.symbol: p.ltp_paise for i, p in s.execute(select(Instrument, PriceSnapshot).join(PriceSnapshot))}
        counts = price_service.refresh_prices(s, SimulatedProvider(sigma=0.01))
        after = {i.symbol: p for i, p in s.execute(select(Instrument, PriceSnapshot).join(PriceSnapshot))}
    assert counts == {"live": 0, "simulated": 28, "missing": 0}
    assert sum(after[k].ltp_paise != v for k, v in before.items()) > 15            # most prices moved
    assert all(p.source == PriceSource.SIMULATED and p.low_paise <= p.ltp_paise <= p.high_paise for p in after.values())


def test_health_reports_price_status(seeded):
    with seeded.Session() as s:
        price_service.refresh_prices(s, SimulatedProvider())
    prices = seeded.get("/api/v1/health").json()["prices"]
    assert prices["provider"] == "simulated" and prices["simulated"] == 28

def test_candles_count_ignores_market_holidays(seeded, monkeypatch):
    """Real data has holidays. Asking for 30 candles must return 30 trading days, not 'whatever fits in 45 calendar days'."""
    from datetime import date, timedelta
    from app.providers.base import Candle, PriceProvider

    class WithHolidays(PriceProvider):
        name = "holidays"
        def fetch(self, items): return {}
        def history(self, item, days):
            rows, d, n = [], date.today(), 0
            while len(rows) < days:
                if d.weekday() < 5:
                    n += 1
                    if n % 5 != 0:                                  # every 5th weekday is a "holiday"
                        rows.append(Candle(d, 100, 101, 99, 100, 1000))
                d -= timedelta(days=1)
            return rows[::-1]

    monkeypatch.setattr("app.services.instrument_service.get_provider", lambda: WithHolidays())
    r = seeded.get(f"{I}/TCS/candles?days=30").json()
    assert len(r["candles"]) == 30
