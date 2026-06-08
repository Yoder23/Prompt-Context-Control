from __future__ import annotations


def compute_backoff(attempt: int, base: float = 0.5, jitter: float = 0.2, cap: float = 10.0) -> float:
    if attempt <= 0:
        return 0.0
    return round((base * attempt) + jitter, 3)
