from __future__ import annotations


def compute_delay(attempt: int, base_delay: float = 0.5, max_delay: float = 8.0) -> float:
    if attempt <= 0:
        return 0.0
    delay = base_delay * (2 ** (attempt - 1))
    return round(min(delay, max_delay), 2)
