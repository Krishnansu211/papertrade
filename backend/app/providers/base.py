"""Price provider interface. To add a data source: subclass PriceProvider and register it in get_provider()."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional
from app.models.enums import PriceSource


@dataclass
class ProviderItem:
    """What we ask a provider about. All prices in rupees."""
    symbol: str
    provider_symbol: str
    ltp: float
    prev_close: float
    open: Optional[float] = None
    high: Optional[float] = None
    low: Optional[float] = None
    volume: Optional[int] = None


@dataclass
class Quote:
    ltp: float
    prev_close: float
    open: Optional[float]
    high: Optional[float]
    low: Optional[float]
    volume: Optional[int]
    source: PriceSource


@dataclass
class Candle:
    day: date
    open: float
    high: float
    low: float
    close: float
    volume: Optional[int] = None


class PriceProvider(ABC):
    name = "base"

    @abstractmethod
    def fetch(self, items: List[ProviderItem]) -> Dict[str, Quote]:
        """Return quotes keyed by item.symbol. Symbols that fail may simply be left out."""

    @abstractmethod
    def history(self, item: ProviderItem, days: int) -> List[Candle]:
        """Daily candles, oldest first."""
