from __future__ import annotations


def apply_coupon(amount: float, coupon_pct: float) -> float:
    coupon_pct = max(0.0, min(1.0, coupon_pct))
    return amount * (1.0 - coupon_pct)
