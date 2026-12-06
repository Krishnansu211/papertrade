from functools import lru_cache
from app.core.config import settings
from .base import PriceProvider
from .fallback import FallbackProvider
from .simulated import SimulatedProvider
from .yahoo import YahooProvider


@lru_cache
def get_provider() -> PriceProvider:
    """One shared instance, so the fallback's cool-down state persists between refreshes."""
    if settings.PRICE_PROVIDER == "simulated": return SimulatedProvider()
    return FallbackProvider(YahooProvider())
