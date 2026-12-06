import random
from app.models.enums import PriceSource
from app.providers.base import PriceProvider, ProviderItem, Quote
from app.providers.fallback import FallbackProvider
from app.providers.simulated import SimulatedProvider


def item(sym="TCS", ltp=100.0, prev=100.0): return ProviderItem(sym, sym + ".NS", ltp, prev)


class Broken(PriceProvider):
    name = "broken"; calls = 0
    def fetch(self, items): Broken.calls += 1; raise RuntimeError("yahoo down")
    def history(self, item, days): raise RuntimeError("down")


class Partial(PriceProvider):
    name = "partial"
    def fetch(self, items):
        return {i.symbol: Quote(i.ltp, i.prev_close, None, None, None, None, PriceSource.LIVE) for i in items if i.symbol == "A"}
    def history(self, item, days): return []


def test_simulated_stays_inside_circuit_limits():
    p = SimulatedProvider(sigma=0.5, rng=random.Random(1))            # absurdly volatile on purpose
    for _ in range(200):
        q = p.fetch([item()])["TCS"]
        assert 90.0 <= q.ltp <= 110.0 and q.source == PriceSource.SIMULATED and q.low <= q.ltp <= q.high


def test_simulated_history_is_deterministic_and_valid():
    a, b = SimulatedProvider().history(item(), 60), SimulatedProvider().history(item(), 60)
    assert len(a) == 60 and a == b
    assert all(c.low <= min(c.open, c.close) and c.high >= max(c.open, c.close) and c.day.weekday() < 5 for c in a)


def test_fallback_fills_failed_symbols_with_simulation():
    f = FallbackProvider(Partial())
    out = f.fetch([item("A"), item("B")])
    assert out["A"].source == PriceSource.LIVE and out["B"].source == PriceSource.SIMULATED


def test_fallback_opens_circuit_breaker_after_failure():
    t = [0.0]; Broken.calls = 0
    f = FallbackProvider(Broken(), clock=lambda: t[0])
    assert f.fetch([item()])["TCS"].source == PriceSource.SIMULATED   # still returns prices
    f.fetch([item()]); f.fetch([item()])
    assert Broken.calls == 1                                          # not hammered during cool-down
    t[0] = 31.0
    f.fetch([item()])
    assert Broken.calls == 2                                          # retried after cool-down


def test_fallback_history_uses_simulator_when_primary_fails():
    assert len(FallbackProvider(Broken()).history(item(), 30)) == 30
