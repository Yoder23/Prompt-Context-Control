from __future__ import annotations


def apply_coupon(amount: float, coupon_pct: float) -> float:
    clamped_coupon = min(max(coupon_pct, 0.0), 1.0)
    return amount * (1.0 - clamped_coupon)
