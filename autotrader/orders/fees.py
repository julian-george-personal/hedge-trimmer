"""Estimated fees for a resting (maker) fill. Live orders record what the
exchange actually charged; this is only for paper results."""

import math

MAKER_COEFFICIENTS = {"quadratic": 0.0, "quadratic_with_maker_fees": 0.0175}
TAKER_COEFFICIENT = 0.07  # assumed for any fee type not listed above
BALANCE_PRECISION_DOLLARS = 0.0001


def is_known_fee_type(fee_type: str) -> bool:
    return fee_type in MAKER_COEFFICIENTS


def maker_fee_dollars(fee_type: str, multiplier: float, contracts: float, price_cents: float) -> float:
    coefficient = MAKER_COEFFICIENTS.get(fee_type, TAKER_COEFFICIENT)
    price = price_cents / 100
    raw = coefficient * multiplier * contracts * price * (1 - price)
    units = math.ceil(round(raw / BALANCE_PRECISION_DOLLARS, 6))
    return round(units * BALANCE_PRECISION_DOLLARS, 4)
