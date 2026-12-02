from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
HUNDRED = Decimal(100)


@dataclass(frozen=True)
class TaxBreakdown:
    base: Decimal
    tax: Decimal
    total: Decimal
    rate: Decimal


def compute_tax(
    price: Decimal, rate_percent: Decimal, *, inclusive: bool
) -> TaxBreakdown:
    """GST on a plan price, in Decimal only.

    inclusive: the price already contains tax (base = price / (1 + rate), tax = price - base),
    so the customer pays exactly the price. Otherwise tax is added on top.
    """
    price = price.quantize(CENT, ROUND_HALF_UP)
    rate_percent = rate_percent.quantize(CENT, ROUND_HALF_UP)
    if rate_percent <= 0:
        return TaxBreakdown(price, Decimal("0.00"), price, Decimal("0.00"))
    rate = rate_percent / HUNDRED
    if inclusive:
        base = (price / (1 + rate)).quantize(CENT, ROUND_HALF_UP)
        return TaxBreakdown(base, price - base, price, rate_percent)
    tax = (price * rate).quantize(CENT, ROUND_HALF_UP)
    return TaxBreakdown(price, tax, price + tax, rate_percent)


def split_refund(
    refund_total: Decimal, payment_total: Decimal, payment_tax: Decimal
) -> tuple[Decimal, Decimal]:
    if payment_total <= 0:
        return refund_total, Decimal("0.00")
    tax = (refund_total * payment_tax / payment_total).quantize(CENT, ROUND_HALF_UP)
    return refund_total - tax, tax
