"""Money helpers. The database and services use integer paise; rupees exist only at the API edge."""
from decimal import Decimal, ROUND_HALF_UP


def to_paise(rupees: Decimal) -> int:
    return int((Decimal(rupees) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def fmt_rupees(paise: int) -> str:
    """123456 -> '1234.56'"""
    return str((Decimal(paise) / 100).quantize(Decimal("0.01")))
