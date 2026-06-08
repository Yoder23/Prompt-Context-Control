from retry import compute_delay
from service import retry_request


def test_compute_delay_is_exponential():
    assert compute_delay(1) == 0.5
    assert compute_delay(2) == 1.0
    assert compute_delay(3) == 2.0


def test_service_uses_same_schedule():
    assert retry_request(2) == 1.0
