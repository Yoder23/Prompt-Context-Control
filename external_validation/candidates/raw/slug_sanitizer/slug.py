from __future__ import annotations

import re


def to_slug(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "-", text.strip())
    return cleaned.strip("-")
