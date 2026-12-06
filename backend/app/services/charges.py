"""Delivery-equity charges, Groww-style. Every rate lives here so it is easy to change.
Rates are approximate and for simulation only. DP charges are not simulated."""
from dataclasses import dataclass
from decimal import Decimal as D, ROUND_HALF_UP

BROKERAGE_RATE, BROKERAGE_MIN_PAISE, BROKERAGE_MAX_PAISE = D("0.001"), 500, 2000   # 0.1%, min Rs 5, max Rs 20
STT_RATE = D("0.001")            # 0.1%, both sides (delivery)
EXCHANGE_RATE = D("0.0000307")   # NSE transaction charge
SEBI_RATE = D("0.000001")        # Rs 10 per crore
GST_RATE = D("0.18")             # on brokerage + exchange + SEBI
STAMP_RATE = D("0.00015")        # 0.015%, buy side only


def _r(x: D) -> int:
    return int(x.quantize(D(1), rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class Charges:
    brokerage_paise: int
    stt_paise: int
    exchange_fee_paise: int          # exchange transaction charge + SEBI fee
    gst_paise: int
    stamp_duty_paise: int

    @property
    def total_paise(self) -> int:
        return self.brokerage_paise + self.stt_paise + self.exchange_fee_paise + self.gst_paise + self.stamp_duty_paise


def calculate(side, value_paise: int) -> Charges:
    side = getattr(side, "value", side)
    v = D(value_paise)
    brokerage = min(max(_r(v * BROKERAGE_RATE), BROKERAGE_MIN_PAISE), BROKERAGE_MAX_PAISE)
    exchange, sebi = _r(v * EXCHANGE_RATE), _r(v * SEBI_RATE)
    return Charges(brokerage_paise=brokerage, stt_paise=_r(v * STT_RATE), exchange_fee_paise=exchange + sebi,
                   gst_paise=_r(D(brokerage + exchange + sebi) * GST_RATE),
                   stamp_duty_paise=_r(v * STAMP_RATE) if side == "BUY" else 0)
