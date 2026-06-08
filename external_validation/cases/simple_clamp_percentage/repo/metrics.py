from __future__ import annotations


def success_rate(success: int, total: int) -> float:
    return round((success / total) * 100, 2)
