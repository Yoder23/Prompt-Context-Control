from __future__ import annotations

from backoff import compute_backoff


def next_retry_delay(attempt: int, config: dict | None = None) -> float:
    cfg = config or {}
    return compute_backoff(
        max(0, attempt),
        base=cfg.get("base", 0.5),
        jitter=cfg.get("jitter", 0.2),
        cap=cfg.get("cap", 10.0),
    )
