from pathlib import Path
import shutil

from context_compiler import compile_agent_package
from context_compiler.render import render_agent
from context_compiler.tokenizer import estimate_tokens
from tools.external_validation import evaluate_case, evaluate_case_compare, load_cases, summarize, summarize_compare


def test_external_validation_loads_multiple_cases():
    cases = load_cases(Path("external_validation/cases"))
    case_names = {case.name for case in cases}

    assert {"billing_rounding", "retry_backoff"}.issubset(case_names)


def test_external_validation_scores_reference_solutions(tmp_path: Path):
    cases = load_cases(Path("external_validation/cases"))
    results = [evaluate_case(case, mode="balanced", target_agent="codex") for case in cases]
    summary = summarize(results)

    assert summary["cases"] >= 2
    assert summary["average_compiled_tokens"] > 0
    assert summary["average_token_ratio"] > 0
    assert summary["dominance_pass_rate"] == 1.0
    assert summary["tests_pass_rate"] == 1.0
    assert summary["average_patch_correctness"] == 1.0


def test_external_validation_emits_bundle(tmp_path: Path):
    cases = load_cases(Path("external_validation/cases"))
    case = next(case for case in cases if case.name == "billing_rounding")
    bundle_root = tmp_path / "bundles"

    result = evaluate_case(case, mode="balanced", target_agent="codex", bundle_root=bundle_root)

    assert result["bundle_path"] is not None
    bundle_path = Path(result["bundle_path"])
    assert (bundle_path / "raw_prompt.txt").exists()
    assert (bundle_path / "compiled_prompt.txt").exists()
    assert (bundle_path / "metrics.json").exists()


def test_external_validation_compare_mode_detects_gain(tmp_path: Path):
    cases = load_cases(Path("external_validation/cases"))
    case = next(case for case in cases if case.name == "billing_rounding")

    raw_root = tmp_path / "raw_candidates" / case.name
    compiled_root = tmp_path / "compiled_candidates" / case.name
    shutil.copytree(case.repo_root, raw_root)
    shutil.copytree(case.solution_root, compiled_root)

    result = evaluate_case_compare(
        case,
        mode="balanced",
        target_agent="codex",
        raw_candidate_root=tmp_path / "raw_candidates",
        compiled_candidate_root=tmp_path / "compiled_candidates",
    )

    assert result["compiled_run"]["tests_passed"] >= result["raw_run"]["tests_passed"]
    assert result["patch_correctness_gain"] > 0


def test_external_validation_compare_summary_has_dual_metrics(tmp_path: Path):
    cases = load_cases(Path("external_validation/cases"))
    case = next(case for case in cases if case.name == "retry_backoff")

    raw_root = tmp_path / "raw_candidates" / case.name
    compiled_root = tmp_path / "compiled_candidates" / case.name
    shutil.copytree(case.repo_root, raw_root)
    shutil.copytree(case.solution_root, compiled_root)

    result = evaluate_case_compare(
        case,
        mode="balanced",
        target_agent="codex",
        raw_candidate_root=tmp_path / "raw_candidates",
        compiled_candidate_root=tmp_path / "compiled_candidates",
    )
    summary = summarize_compare([result])

    assert summary["cases"] == 1
    assert summary["compiled_tests_pass_rate"] == 1.0
    assert summary["raw_tests_pass_rate"] == 0.0
    assert summary["average_patch_correctness_gain"] > 0
    assert summary["dominance_pass_rate"] == 1.0


def test_discount_floor_prompt_includes_boundary_invariant_guidance():
    raw = Path("external_validation/cases/discount_cap/input.txt").read_text(encoding="utf-8")
    package = compile_agent_package(raw, mode="balanced", target_agent="codex")
    prompt = render_agent(package).lower()

    assert "rounding order" in prompt
    assert "boundary tests" in prompt
    assert "decimal precision" in prompt


def test_discount_floor_cleaned_prompt_is_not_longer_than_raw_prompt():
    raw = Path("external_validation/cases/discount_cap/input.txt").read_text(encoding="utf-8")
    package = compile_agent_package(raw, mode="balanced", target_agent="codex")
    prompt = render_agent(package)

    assert estimate_tokens(prompt) <= estimate_tokens(raw)


def test_ready_execution_render_omits_metadata_footer_for_speed():
    raw = Path("external_validation/cases/discount_cap/input.txt").read_text(encoding="utf-8")
    package = compile_agent_package(raw, mode="balanced", target_agent="codex")
    prompt = render_agent(package)

    assert "Reliability status:" not in prompt
    assert "Recommended action:" not in prompt
