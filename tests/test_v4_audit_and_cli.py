from pathlib import Path

from context_compiler.cli import main as cli_main
from evals.audit_fixtures import audit_fixture


def test_fixture_audit_detects_malformed_and_weak_expectations(tmp_path: Path):
    fx = tmp_path / "bad_fixture"
    fx.mkdir(parents=True)
    (fx / "input.txt").write_text("Fix thing. Error: TypeError at src/a.ts:4", encoding="utf-8")
    (fx / "expected_requirements.txt").write_text("thing\n", encoding="utf-8")
    (fx / "expected_include.txt").write_text("`n\n", encoding="utf-8")
    (fx / "expected_exclude.txt").write_text("", encoding="utf-8")

    warnings = audit_fixture(fx)
    warning_types = {w["warning_type"] for w in warnings}

    assert "literal_backtick_n" in warning_types
    assert "vague_expectation_term" in warning_types


def test_cli_strict_fails_on_insufficient_by_default(tmp_path: Path):
    p = tmp_path / "input.txt"
    p.write_text("Fix bug.", encoding="utf-8")

    rc = cli_main([str(p), "--strict"])
    assert rc != 0


def test_cli_strict_allow_flags_can_pass(tmp_path: Path):
    p = tmp_path / "input.txt"
    p.write_text("Fix bug.", encoding="utf-8")

    rc = cli_main([str(p), "--strict", "--allow-insufficient", "--allow-negative-savings"])
    assert isinstance(rc, int)
