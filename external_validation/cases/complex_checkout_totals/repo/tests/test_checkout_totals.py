from cart_totals import calculate_total


def test_coupon_applied_before_tax():
    assert calculate_total(100.0, 0.10, 0.20) == 88.0


def test_no_coupon_still_applies_tax():
    assert calculate_total(100.0, 0.10, 0.0) == 110.0


def test_coupon_is_clamped():
    assert calculate_total(50.0, 0.10, 1.5) == 0.0
