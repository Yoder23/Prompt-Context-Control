from __future__ import annotations


def normalize_report_path(path: str) -> str:
    normalized = path.replace("\\", "/").split(":", 1)[-1].lstrip("/")
    return normalized.split("/", 1)[-1] if "/" in normalized else normalized
