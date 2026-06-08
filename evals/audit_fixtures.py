from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MALFORMED_PATTERNS = [
    ("literal_backtick_n", re.compile(r"`n")),
    ("escaped_newline_literal", re.compile(r"\\n")),
]
VAGUE_TERMS = {"target", "scope", "thing", "stuff", "fix"}


def _lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [ln.strip().lstrip("\ufeff") for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _warn(warnings: list[dict], fixture: str, warning_type: str, suggested_fix: str, level: str = "warn") -> None:
    warnings.append(
        {
            "fixture": fixture,
            "warning_type": warning_type,
            "suggested_fix": suggested_fix,
            "level": level,
        }
    )


def audit_fixture(path: Path) -> list[dict]:
    warnings: list[dict] = []
    fixture = path.name

    input_text = (path / "input.txt").read_text(encoding="utf-8", errors="replace") if (path / "input.txt").exists() else ""
    expected_requirements = _lines(path / "expected_requirements.txt")
    expected_include = _lines(path / "expected_include.txt")
    expected_exclude = _lines(path / "expected_exclude.txt")

    for file_name in ["expected_requirements.txt", "expected_include.txt", "expected_exclude.txt", "input.txt"]:
        file_path = path / file_name
        if not file_path.exists():
            continue
        content = file_path.read_text(encoding="utf-8", errors="replace")
        for warning_type, pattern in MALFORMED_PATTERNS:
            if pattern.search(content):
                _warn(warnings, fixture, warning_type, f"Replace malformed literal in {file_name} with real line breaks.", level="error")

    obvious_evidence = bool(re.search(r"typeerror|assertionerror|error:|traceback|expected .* got .*|(?:[\w.-]+/)+[\w.-]+\.[A-Za-z0-9]+", input_text, re.I))
    if obvious_evidence and not expected_include:
        _warn(warnings, fixture, "empty_expected_include_with_evidence", "Add evidence/file-path expectations to expected_include.txt.")

    explicit_requirements = bool(re.search(r"must|should|need to|expected|preserve|do not|don't|avoid|update tests|add tests|keep unchanged|minimal change", input_text, re.I))
    if explicit_requirements and not expected_requirements:
        _warn(warnings, fixture, "empty_expected_requirements_with_explicit_requirements", "Add explicit requirement phrases to expected_requirements.txt.")

    if expected_exclude == [] and re.search(r"webhook received|package-lock|yarn\.lock|unrelated file|profileavatar", input_text, re.I):
        _warn(
            warnings,
            fixture,
            "unchecked_noisy_input",
            "Add explicit absence checks in tests or expected_exclude.txt for noisy data/leak risk.",
        )

    for term in expected_requirements + expected_include + expected_exclude:
        norm = term.lower().strip()
        if norm in VAGUE_TERMS:
            _warn(warnings, fixture, "vague_expectation_term", f"Replace vague term '{term}' with concrete phrase from input/output.")

    return warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit fixture expectation quality and malformed files.")
    parser.add_argument("--fixtures", default="tests/fixtures", help="Fixture root directory")
    parser.add_argument("--strict", action="store_true", help="Fail on weak expectations in addition to malformed files.")
    args = parser.parse_args()

    root = ROOT / args.fixtures
    fixtures = sorted([p for p in root.iterdir() if p.is_dir()]) if root.exists() else []
    if not fixtures:
        print("No fixtures found.")
        return 1

    all_warnings: list[dict] = []
    for fixture in fixtures:
        all_warnings.extend(audit_fixture(fixture))

    if not all_warnings:
        print("Fixture audit passed with no warnings.")
        return 0

    for item in all_warnings:
        print(f"{item['fixture']} | {item['level']} | {item['warning_type']} | {item['suggested_fix']}")

    has_error = any(item["level"] == "error" for item in all_warnings)
    if has_error:
        return 2
    if args.strict and all_warnings:
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
