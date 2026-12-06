import pytest
from app.services.charges import calculate


def test_buy_charges_on_10k():
    c = calculate("BUY", 1_000_000)                    # Rs 10,000
    assert (c.brokerage_paise, c.stt_paise, c.exchange_fee_paise, c.gst_paise, c.stamp_duty_paise) == (1000, 1000, 32, 186, 150)
    assert c.total_paise == 2368


def test_sell_has_no_stamp_duty():
    c = calculate("SELL", 1_000_000)
    assert c.stamp_duty_paise == 0 and c.total_paise == 2218


def test_brokerage_is_capped_at_20_and_floored_at_5():
    assert calculate("BUY", 10_000_000).brokerage_paise == 2000       # Rs 1,00,000 -> 0.1% = Rs 100, capped
    assert calculate("BUY", 100_000).brokerage_paise == 500           # Rs 1,000 -> 0.1% = Rs 1, floored


def test_gst_only_on_brokerage_and_exchange_fees():
    c = calculate("BUY", 10_000_000)
    assert c.gst_paise == round((c.brokerage_paise + c.exchange_fee_paise) * 0.18)


@pytest.mark.parametrize("value", [1, 999, 123_456, 98_765_432])
def test_total_is_sum_of_parts_and_never_negative(value):
    c = calculate("SELL", value)
    assert c.total_paise == c.brokerage_paise + c.stt_paise + c.exchange_fee_paise + c.gst_paise + c.stamp_duty_paise >= 0
