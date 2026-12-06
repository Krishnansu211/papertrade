import math
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional
from app.models.enums import PriceSource
from .base import Candle, PriceProvider, ProviderItem, Quote


def _num(x) -> Optional[float]:
    try:
        x = float(x)
        return None if math.isnan(x) or x <= 0 else x
    except (TypeError, ValueError):
        return None


class YahooProvider(PriceProvider):
    """Unofficial Yahoo Finance data through yfinance. Can be delayed, throttled, or break without notice."""
    name = "yahoo"

    def _one(self, it: ProviderItem) -> Optional[Quote]:
        import yfinance as yf
        fi = yf.Ticker(it.provider_symbol).fast_info
        ltp, prev = _num(fi["last_price"]), _num(fi["previous_close"])
        if ltp is None or prev is None: return None
        vol = _num(fi["last_volume"]) if "last_volume" in fi.keys() else None
        return Quote(ltp=round(ltp, 2), prev_close=round(prev, 2), open=_num(fi["open"]), high=_num(fi["day_high"]),
                     low=_num(fi["day_low"]), volume=int(vol) if vol else None, source=PriceSource.LIVE)

    def _safe(self, it):
        try: return it.symbol, self._one(it)
        except Exception: return it.symbol, None

    def fetch(self, items: List[ProviderItem]) -> Dict[str, Quote]:
        with ThreadPoolExecutor(8) as ex:
            return {s: q for s, q in ex.map(self._safe, items) if q}

    def history(self, item: ProviderItem, days: int) -> List[Candle]:
        import yfinance as yf
        df = yf.Ticker(item.provider_symbol).history(period="1y" if days > 180 else "6mo")
        if df is None or len(df) < 5: raise RuntimeError("no history from Yahoo")
        rows = [Candle(i.date(), round(float(r["Open"]), 2), round(float(r["High"]), 2), round(float(r["Low"]), 2),
                       round(float(r["Close"]), 2), int(r["Volume"])) for i, r in df.iterrows()]
        return rows[-days:]
