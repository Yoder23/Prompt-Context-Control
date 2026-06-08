from __future__ import annotations

from pathlib import Path


def pytest_ignore_collect(collection_path: Path, config) -> bool:
    parts = collection_path.parts
    return "external_validation" in parts and ("cases" in parts or "candidates" in parts)