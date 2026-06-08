from metrics import success_rate


def test_normal_rate():
    assert success_rate(8, 10) == 80.0


def test_clamps_over_100_percent():
    assert success_rate(12, 10) == 100.0


def test_clamps_negative_rate():
    assert success_rate(-1, 10) == 0.0


def test_zero_total_is_safe():
    assert success_rate(0, 0) == 0.0
