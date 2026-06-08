from __future__ import annotations

import re


def normalize_username(raw: str) -> str:
    lowered = raw.strip().lower()
    collapsed = re.sub(r"[^a-z0-9]+", "_", lowered)
    return collapsed.strip("_")
