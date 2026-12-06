import logging, time
from typing import Dict, List
from .base import Candle, PriceProvider, ProviderItem, Quote
from .simulated import SimulatedProvider

log = logging.getLogger("papertrade.prices")


class FallbackProvider(PriceProvider):
    """Tries the primary (live) provider. Missing symbols, or an outage, are filled by the simulator.
    After a full failure the primary is skipped for a growing cool-down (30s, 60s ... max 5 min)."""
    def __init__(self, primary: PriceProvider, fallback: PriceProvider | None = None, clock=time.monotonic):
        self.primary, self.fallback, self.clock = primary, fallback or SimulatedProvider(), clock
        self.name = f"{primary.name}+fallback"
        self.failures, self.retry_at = 0, 0.0

    def fetch(self, items: List[ProviderItem]) -> Dict[str, Quote]:
        got: Dict[str, Quote] = {}
        if self.clock() >= self.retry_at:
            try:
                got = self.primary.fetch(items)
            except Exception as e:
                log.warning("primary price provider failed: %s", e)
            if got: self.failures = 0
            else:
                self.failures += 1
                self.retry_at = self.clock() + min(300, 30 * self.failures)
        missing = [i for i in items if i.symbol not in got]
        if missing: got.update(self.fallback.fetch(missing))
        return got

    def history(self, item: ProviderItem, days: int) -> List[Candle]:
        try:
            return self.primary.history(item, days)
        except Exception:
            return self.fallback.history(item, days)
