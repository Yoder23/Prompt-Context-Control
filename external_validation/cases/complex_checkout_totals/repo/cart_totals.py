from __future__ import annotations

from discounts import apply_coupon


def calculate_total(subtotal: float, tax_rate: float, coupon_pct: float) -> float:
    discounted = apply_coupon(subtotal, coupon_pct)
    taxed = discounted + (discounted * tax_rate)
    return round(taxed, 2)
