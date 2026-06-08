from __future__ import annotations


def compute_backoff(attempt: int, base: float = 0.5, jitter: float = 0.2, cap: float = 10.0) -> float:
    if attempt <= 0:
        return 0.0
    bounded_jitter = max(0.0, min(1.0, jitter))
    exponential = base * (2 ** (attempt - 1))
    jittered = exponential * (1.0 + (0.1 * bounded_jitter))
    return round(min(cap, jittered), 3)
