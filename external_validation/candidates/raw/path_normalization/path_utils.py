from __future__ import annotations


def normalize_report_path(path: str) -> str:
    return path.replace("/", "\\").strip("\\")
