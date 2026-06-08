from pathlib import Path

from context_compiler import compile_agent_package


def _lines(path: Path) -> list[str]:
    return [ln.strip().lstrip("\ufeff") for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def test_universal_fixtures_have_expected_status_and_package_type():
    root = Path("tests/fixtures")
    fixtures = sorted([p for p in root.iterdir() if p.is_dir()])
    assert fixtures

    for fixture in fixtures:
        raw = (fixture / "input.txt").read_text(encoding="utf-8")
        package = compile_agent_package(raw, mode="balanced")

        expected_status = (fixture / "expected_status.txt").read_text(encoding="utf-8").strip().lstrip("\ufeff")
        expected_type = (fixture / "expected_package_type.txt").read_text(encoding="utf-8").strip().lstrip("\ufeff")
        assert package.status.value == expected_status
        assert package.package_type.value == expected_type


def test_universal_fixtures_preserve_expected_requirements_and_context_signals():
    root = Path("tests/fixtures")
    fixtures = sorted([p for p in root.iterdir() if p.is_dir()])
    for fixture in fixtures:
        raw = (fixture / "input.txt").read_text(encoding="utf-8")
        package = compile_agent_package(raw, mode="balanced")
        rendered = package.optimized_prompt + "\n" + package.variants.get("compact", "")

        expected_requirements = _lines(fixture / "expected_requirements.txt")
        expected_include = _lines(fixture / "expected_include.txt")
        expected_exclude = _lines(fixture / "expected_exclude.txt")

        included_text = "\n".join(seg.content + "\n" + (seg.summary or "") for seg in package.included_context + package.summarized_context)
        excluded_text = "\n".join(seg.content + "\n" + (seg.summary or "") for seg in package.excluded_context)

        for req in expected_requirements:
            assert req.lower() in rendered.lower()
        for inc in expected_include:
            assert inc.lower() in included_text.lower() or inc.lower() in rendered.lower()
        for exc in expected_exclude:
            assert exc.lower() in excluded_text.lower()


def test_universal_fixtures_respect_token_caps_when_present():
    root = Path("tests/fixtures")
    fixtures = sorted([p for p in root.iterdir() if p.is_dir()])
    for fixture in fixtures:
        raw = (fixture / "input.txt").read_text(encoding="utf-8")
        package = compile_agent_package(raw, mode="balanced")
        max_tokens = int((fixture / "expected_max_tokens.txt").read_text(encoding="utf-8").strip().lstrip("\ufeff"))
        assert package.token_report.compiled_input_tokens <= max_tokens
