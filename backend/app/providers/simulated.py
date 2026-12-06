import random
from datetime import date, timedelta
from typing import Dict, List
from app.models.enums import PriceSource
from .base import Candle, PriceProvider, ProviderItem, Quote


class SimulatedProvider(PriceProvider):
    """Random walk around the last price. Keeps the demo alive when Yahoo is down or the market is closed."""
    name = "simulated"

    def __init__(self, sigma: float = 0.0006, circuit: float = 0.10, rng: random.Random | None = None):
        self.sigma, self.circuit, self.rng = sigma, circuit, rng or random.Random()

    def fetch(self, items: List[ProviderItem]) -> Dict[str, Quote]:
        out = {}
        for it in items:
            ltp = it.ltp * (1 + self.rng.gauss(0, self.sigma))
            lo, hi = it.prev_close * (1 - self.circuit), it.prev_close * (1 + self.circuit)   # like exchange circuit limits
            ltp = round(min(max(ltp, lo), hi), 2)
            out[it.symbol] = Quote(ltp=ltp, prev_close=it.prev_close, open=it.open or it.ltp,
                                   high=round(max(it.high or ltp, ltp), 2), low=round(min(it.low or ltp, ltp), 2),
                                   volume=(it.volume or 0) + self.rng.randint(50, 5000), source=PriceSource.SIMULATED)
        return out

    def history(self, item: ProviderItem, days: int) -> List[Candle]:
        rng, price, d, rows = random.Random(item.symbol), item.ltp, date.today(), []   # same symbol -> same chart
        while len(rows) < days:
            if d.weekday() < 5:
                prev = price / (1 + rng.gauss(0.0004, 0.012))
                hi = max(price, prev) * (1 + abs(rng.gauss(0, 0.004)))
                lo = min(price, prev) * (1 - abs(rng.gauss(0, 0.004)))
                rows.append(Candle(d, round(prev, 2), round(hi, 2), round(lo, 2), round(price, 2), rng.randint(10_000, 5_000_000)))
                price = prev
            d -= timedelta(days=1)
        return rows[::-1]
