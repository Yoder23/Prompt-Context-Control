from pricing import apply_discount


def test_discount_respects_minimum_price_floor():
    assert apply_discount(10.0, 0.95, 2.0) == 2.0


def test_discount_normal_case():
    assert apply_discount(10.0, 0.2, 2.0) == 8.0
