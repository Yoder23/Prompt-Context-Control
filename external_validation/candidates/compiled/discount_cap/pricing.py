from __future__ import annotations


def apply_discount(price: float, discount_rate: float, min_price: float) -> float:
    discounted = price * (1.0 - discount_rate)
    return round(max(min_price, discounted), 2)
