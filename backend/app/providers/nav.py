"""Mutual fund NAV providers. NAV is published once per business day, so this is called rarely and results are stored in mf_nav.
No fake fallback for real funds: if mfapi.in is unreachable we keep the last stored NAV, or say so."""
import random
from abc import ABC, abstractmethod
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from typing import List, Tuple
import httpx
from app.core.config import settings

NavRow = Tuple[date, Decimal]
Q = Decimal("0.0001")


class NavProvider(ABC):
    name = "base"

    @abstractmethod
    def latest(self, code: int) -> NavRow: ...

    @abstractmethod
    def history(self, code: int, days: int) -> List[NavRow]:
        """Oldest first."""


class MfApiProvider(NavProvider):
    """Free community API built on AMFI data: https://www.mfapi.in. No key needed. Can be slow or occasionally down."""
    name = "mfapi.in"
    BASE = "https://api.mfapi.in"

    def _get(self, path: str) -> dict:
        r = httpx.get(self.BASE + path, timeout=15, follow_redirects=True)
        r.raise_for_status()
        return r.json()

    @staticmethod
    def _row(item: dict) -> NavRow:
        return datetime.strptime(item["date"], "%d-%m-%Y").date(), Decimal(str(item["nav"])).quantize(Q)

    def latest(self, code: int) -> NavRow:
        data = self._get(f"/mf/{code}/latest").get("data") or []
        if not data: raise RuntimeError(f"no NAV for scheme {code}")
        return self._row(data[0])

    def history(self, code: int, days: int) -> List[NavRow]:
        data = self._get(f"/mf/{code}").get("data") or []                   # newest first
        if not data: raise RuntimeError(f"no NAV history for scheme {code}")
        cutoff = datetime.strptime(data[0]["date"], "%d-%m-%Y").date() - timedelta(days=days)
        rows = [self._row(d) for d in data]
        return sorted(r for r in rows if r[0] >= cutoff)


class SimulatedNavProvider(NavProvider):
    """Deterministic made-up NAVs for offline demos. Set NAV_PROVIDER=simulated. Never used unless you ask for it."""
    name = "simulated"
    EPOCH = date(2023, 1, 2)

    def _series(self, code: int) -> List[NavRow]:
        rng, nav, d, out = random.Random(code), 10 + (code % 90), self.EPOCH, []
        while d <= date.today():
            if d.weekday() < 5:
                nav *= 1 + rng.gauss(0.0004, 0.008)
                out.append((d, Decimal(str(round(nav, 4))).quantize(Q)))
            d += timedelta(days=1)
        return out

    def latest(self, code: int) -> NavRow:
        return self._series(code)[-1]

    def history(self, code: int, days: int) -> List[NavRow]:
        s = self._series(code)
        cutoff = s[-1][0] - timedelta(days=days)
        return [r for r in s if r[0] >= cutoff]


@lru_cache
def get_nav_provider() -> NavProvider:
    return SimulatedNavProvider() if settings.NAV_PROVIDER == "simulated" else MfApiProvider()
