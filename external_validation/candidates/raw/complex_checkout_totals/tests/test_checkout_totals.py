from cart_totals import calculate_total


def test_coupon_applied_before_tax():
    assert calculate_total(100.0, 0.10, 0.20) == 88.0


def test_no_coupon_still_applies_tax():
    assert calculate_total(100.0, 0.10, 0.0) == 110.0


def test_coupon_is_clamped():
    assert calculate_total(50.0, 0.10, 1.5) == 0.0


def test_coupon_threshold_zero_keeps_subtotal_taxed():
    assert calculate_total(80.0, 0.25, 0.0) == 100.0


def test_coupon_threshold_one_zeroes_total_before_tax():
    assert calculate_total(80.0, 0.25, 1.0) == 0.0


def test_negative_coupon_is_clamped_to_zero():
    assert calculate_total(100.0, 0.10, -0.25) == 110.0


def test_decimal_precision_rounding_edge_case():
    assert calculate_total(0.03, 0.10, 1.0 / 3.0) == 0.02
