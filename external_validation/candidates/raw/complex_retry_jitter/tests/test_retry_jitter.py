from client import next_retry_delay


def test_backoff_respects_cap():
    assert next_retry_delay(3, {"base": 1.0, "jitter": 0.2, "cap": 2.0}) <= 2.0


def test_backoff_is_monotonic_before_cap():
    d1 = next_retry_delay(1, {"base": 0.5, "jitter": 0.2, "cap": 8.0})
    d2 = next_retry_delay(2, {"base": 0.5, "jitter": 0.2, "cap": 8.0})
    assert d2 >= d1
