from __future__ import annotations


def success_rate(success: int, total: int) -> float:
    if total <= 0:
        return 0.0
    value = (success / total) * 100
    return round(max(0.0, min(100.0, value)), 2)
