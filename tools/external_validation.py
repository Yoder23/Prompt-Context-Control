from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from context_compiler import compile_agent_package
from context_compiler.handoff import select_handoff_prompt, token_overhead_breakdown
from context_compiler.render import render_agent, render_compact, render_max_savings
from context_compiler.tokenizer import estimate_tokens


@dataclass(frozen=True)
class ValidationCase:
    name: str
    path: Path
    prompt_path: Path
    repo_root: Path
    solution_root: Path
    test_command: list[str]


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _safe_relpath(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _file_digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8192), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _snapshot(root: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_dir() or path.name == "__pycache__" or path.suffix == ".pyc":
            continue
        files[_safe_relpath(path, root)] = _file_digest(path)
    return files


def _changed_files(base_root: Path, other_root: Path) -> list[str]:
    base = _snapshot(base_root)
    other = _snapshot(other_root)
    return sorted(set(base) ^ set(other) | {path for path in base.keys() & other.keys() if base[path] != other[path]})


def _read_command(path: Path) -> list[str]:
    command = _read_text(path).strip()
    if not command:
        return [sys.executable, "-m", "pytest", "-q"]
    return json.loads(command) if command.startswith("[") else command.split()


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def load_cases(root: Path) -> list[ValidationCase]:
    cases: list[ValidationCase] = []
    for path in sorted([p for p in root.iterdir() if p.is_dir()]):
        prompt_path = path / "input.txt"
        repo_root = path / "repo"
        solution_root = path / "solution"
        command_path = path / "test_command.json"
        if not prompt_path.exists() or not repo_root.exists() or not solution_root.exists():
            continue
        test_command = _read_command(command_path) if command_path.exists() else [sys.executable, "-m", "pytest", "-q"]
        cases.append(ValidationCase(path.name, path, prompt_path, repo_root, solution_root, test_command))
    return cases


def _run_tests(repo_root: Path, command: list[str]) -> dict[str, object]:
    completed = subprocess.run(command, cwd=repo_root, capture_output=True, text=True)
    return {
        "returncode": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "passed": completed.returncode == 0,
    }


def _copy_tree(source: Path, destination: Path) -> None:
    shutil.copytree(source, destination, dirs_exist_ok=True)


def _select_handoff_prompt(raw_prompt: str, package) -> str:
    return select_handoff_prompt(raw_prompt, package, strict_dominance=True)


def _resolve_candidate_case_root(candidate_root: Path | None, case: ValidationCase) -> Path:
    if candidate_root is None:
        return case.solution_root
    path = candidate_root / case.name
    if not path.exists():
        raise FileNotFoundError(f"candidate case path does not exist: {path}")
    return path


def _score_candidate(case: ValidationCase, candidate_case_root: Path) -> dict:
    reference_changed_files = _changed_files(case.repo_root, case.solution_root)

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_repo = Path(temp_dir) / case.name
        _copy_tree(case.repo_root, temp_repo)
        _copy_tree(candidate_case_root, temp_repo)
        test_result = _run_tests(temp_repo, case.test_command)

    actual_changed_files = _changed_files(case.repo_root, candidate_case_root)
    exact_files_match = int(actual_changed_files == reference_changed_files)
    tests_passed = int(bool(test_result["passed"]))
    patch_correctness = round((exact_files_match + tests_passed) / 2, 2)

    return {
        "reference_changed_files": reference_changed_files,
        "actual_changed_files": actual_changed_files,
        "files_touched": len(actual_changed_files),
        "tests_passed": tests_passed,
        "tests_returncode": test_result["returncode"],
        "patch_correctness": patch_correctness,
    }


def _write_bundle(case: ValidationCase, target_agent: str, mode: str, raw_prompt: str, compiled_prompt: str, bundle_root: Path, metrics: dict) -> str:
    bundle_path = bundle_root / case.name / target_agent / mode
    bundle_path.mkdir(parents=True, exist_ok=True)
    (bundle_path / "raw_prompt.txt").write_text(raw_prompt, encoding="utf-8")
    (bundle_path / "compiled_prompt.txt").write_text(compiled_prompt, encoding="utf-8")
    (bundle_path / "test_command.json").write_text(json.dumps(case.test_command), encoding="utf-8")
    (bundle_path / "run_instructions.txt").write_text(
        "Run the case twice against repo/:\n"
        "1) use raw_prompt.txt\n"
        "2) use compiled_prompt.txt\n"
        "Save resulting patched trees under compare_raw_root/<case>/ and compare_compiled_root/<case>/, then run compare mode.",
        encoding="utf-8",
    )
    (bundle_path / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return str(bundle_path)


def evaluate_case(case: ValidationCase, mode: str, target_agent: str, candidate_root: Path | None = None, bundle_root: Path | None = None) -> dict:
    raw_prompt = _read_text(case.prompt_path)
    package = compile_agent_package(raw_prompt, mode=mode, target_agent=target_agent)
    compiled_prompt = _select_handoff_prompt(raw_prompt, package)

    metrics = token_overhead_breakdown(raw_prompt, compiled_prompt)

    candidate_case_root = _resolve_candidate_case_root(candidate_root, case)
    scored = _score_candidate(case, candidate_case_root)

    result = {
        "case": case.name,
        "agent": target_agent,
        "mode": mode,
        "raw_tokens": metrics["raw_tokens"],
        "compiled_tokens": metrics["full_output_tokens"],
        "metadata_tokens": metrics["metadata_tokens"],
        "structural_overhead_tokens": metrics["structural_overhead_tokens"],
        "token_delta": metrics["token_delta"],
        "token_ratio": metrics["token_ratio"],
        "dominance_pass": metrics["dominance_pass"],
        "reference_changed_files": scored["reference_changed_files"],
        "actual_changed_files": scored["actual_changed_files"],
        "files_touched": scored["files_touched"],
        "tests_passed": scored["tests_passed"],
        "tests_returncode": scored["tests_returncode"],
        "patch_correctness": scored["patch_correctness"],
        "bundle_path": None,
        "status": package.status.value,
        "package_type": package.package_type.value,
        "compiled_prompt": compiled_prompt,
    }

    if bundle_root:
        result["bundle_path"] = _write_bundle(case, target_agent, mode, raw_prompt, compiled_prompt, bundle_root, result)

    return result


def evaluate_case_compare(
    case: ValidationCase,
    mode: str,
    target_agent: str,
    raw_candidate_root: Path,
    compiled_candidate_root: Path,
    bundle_root: Path | None = None,
) -> dict:
    raw_prompt = _read_text(case.prompt_path)
    package = compile_agent_package(raw_prompt, mode=mode, target_agent=target_agent)
    compiled_prompt = _select_handoff_prompt(raw_prompt, package)

    metrics = token_overhead_breakdown(raw_prompt, compiled_prompt)

    raw_scored = _score_candidate(case, _resolve_candidate_case_root(raw_candidate_root, case))
    compiled_scored = _score_candidate(case, _resolve_candidate_case_root(compiled_candidate_root, case))

    result = {
        "case": case.name,
        "agent": target_agent,
        "mode": mode,
        "raw_prompt_tokens": metrics["raw_tokens"],
        "compiled_prompt_tokens": metrics["full_output_tokens"],
        "metadata_tokens": metrics["metadata_tokens"],
        "structural_overhead_tokens": metrics["structural_overhead_tokens"],
        "prompt_token_delta": metrics["token_delta"],
        "prompt_token_ratio": metrics["token_ratio"],
        "dominance_pass": metrics["dominance_pass"],
        "raw_run": raw_scored,
        "compiled_run": compiled_scored,
        "patch_correctness_gain": round(compiled_scored["patch_correctness"] - raw_scored["patch_correctness"], 2),
        "tests_pass_gain": compiled_scored["tests_passed"] - raw_scored["tests_passed"],
        "files_touched_delta": compiled_scored["files_touched"] - raw_scored["files_touched"],
        "bundle_path": None,
        "status": package.status.value,
        "package_type": package.package_type.value,
    }

    if bundle_root:
        result["bundle_path"] = _write_bundle(case, target_agent, mode, raw_prompt, compiled_prompt, bundle_root, result)

    return result


def summarize(results: list[dict]) -> dict:
    count = max(1, len(results))
    return {
        "cases": len(results),
        "average_raw_tokens": round(sum(r["raw_tokens"] for r in results) / count, 2),
        "average_compiled_tokens": round(sum(r["compiled_tokens"] for r in results) / count, 2),
        "average_metadata_tokens": round(sum(r["metadata_tokens"] for r in results) / count, 2),
        "average_structural_overhead_tokens": round(sum(r["structural_overhead_tokens"] for r in results) / count, 2),
        "average_token_delta": round(sum(r["token_delta"] for r in results) / count, 2),
        "average_token_ratio": round(sum(r["token_ratio"] for r in results) / count, 3),
        "dominance_pass_rate": round(sum(1 for r in results if r["dominance_pass"]) / count, 3),
        "average_files_touched": round(sum(r["files_touched"] for r in results) / count, 2),
        "tests_pass_rate": round(sum(r["tests_passed"] for r in results) / count, 3),
        "average_patch_correctness": round(sum(r["patch_correctness"] for r in results) / count, 3),
    }


def summarize_compare(results: list[dict]) -> dict:
    count = max(1, len(results))
    dominance_wins = [
        1
        if (
            r["compiled_prompt_tokens"] <= r["raw_prompt_tokens"]
            and r["compiled_run"]["tests_passed"] >= r["raw_run"]["tests_passed"]
            and r["compiled_run"]["patch_correctness"] >= r["raw_run"]["patch_correctness"]
        )
        else 0
        for r in results
    ]
    return {
        "cases": len(results),
        "average_raw_prompt_tokens": round(sum(r["raw_prompt_tokens"] for r in results) / count, 2),
        "average_compiled_prompt_tokens": round(sum(r["compiled_prompt_tokens"] for r in results) / count, 2),
        "average_metadata_tokens": round(sum(r["metadata_tokens"] for r in results) / count, 2),
        "average_structural_overhead_tokens": round(sum(r["structural_overhead_tokens"] for r in results) / count, 2),
        "average_prompt_token_delta": round(sum(r["prompt_token_delta"] for r in results) / count, 2),
        "average_prompt_token_ratio": round(sum(r["prompt_token_ratio"] for r in results) / count, 3),
        "raw_tests_pass_rate": round(sum(r["raw_run"]["tests_passed"] for r in results) / count, 3),
        "compiled_tests_pass_rate": round(sum(r["compiled_run"]["tests_passed"] for r in results) / count, 3),
        "raw_patch_correctness": round(sum(r["raw_run"]["patch_correctness"] for r in results) / count, 3),
        "compiled_patch_correctness": round(sum(r["compiled_run"]["patch_correctness"] for r in results) / count, 3),
        "average_patch_correctness_gain": round(sum(r["patch_correctness_gain"] for r in results) / count, 3),
        "average_tests_pass_gain": round(sum(r["tests_pass_gain"] for r in results) / count, 3),
        "average_files_touched_delta": round(sum(r["files_touched_delta"] for r in results) / count, 3),
        "dominance_pass_rate": round(sum(dominance_wins) / count, 3),
    }


def _print_single_results(results: list[dict]) -> None:
    for result in results:
        print(
            f"{result['case']} | {result['agent']} | {result['mode']} | raw={result['raw_tokens']} | compiled={result['compiled_tokens']} | "
            f"files={result['files_touched']} | tests={result['tests_passed']} | patch={result['patch_correctness']}"
        )


def _print_compare_results(results: list[dict]) -> None:
    for result in results:
        print(
            f"{result['case']} | {result['agent']} | {result['mode']} | raw_tokens={result['raw_prompt_tokens']} | "
            f"compiled_tokens={result['compiled_prompt_tokens']} | raw_patch={result['raw_run']['patch_correctness']} | "
            f"compiled_patch={result['compiled_run']['patch_correctness']} | gain={result['patch_correctness_gain']}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="External validation for messy prompt -> compiler -> coding-agent handoff.")
    parser.add_argument("--cases", default="external_validation/cases", help="Root folder containing validation cases.")
    parser.add_argument("--candidate-root", help="Optional root folder containing candidate case checkouts.")
    parser.add_argument("--compare-raw-root", help="Root folder for patches produced from raw messy prompts.")
    parser.add_argument("--compare-compiled-root", help="Root folder for patches produced from compiled prompts.")
    parser.add_argument("--mode", default="balanced", help="Compiler mode to run.")
    parser.add_argument("--agent", default="codex", help="Target agent label to compile for.")
    parser.add_argument("--modes", help="Comma-separated mode matrix. Overrides --mode.")
    parser.add_argument("--agents", help="Comma-separated agent matrix. Overrides --agent.")
    parser.add_argument("--out", help="Optional output JSON path.")
    parser.add_argument("--bundle-root", help="Optional folder where raw/compiled prompt bundles are written.")
    args = parser.parse_args()

    case_root = ROOT / args.cases
    cases = load_cases(case_root)
    if not cases:
        print(f"No validation cases found in {case_root}")
        return 1

    modes = _split_csv(args.modes) if args.modes else [args.mode]
    agents = _split_csv(args.agents) if args.agents else [args.agent]

    candidate_root = (ROOT / args.candidate_root) if args.candidate_root else None
    raw_root = (ROOT / args.compare_raw_root) if args.compare_raw_root else None
    compiled_root = (ROOT / args.compare_compiled_root) if args.compare_compiled_root else None
    bundle_root = (ROOT / args.bundle_root) if args.bundle_root else None
    if bundle_root:
        bundle_root.mkdir(parents=True, exist_ok=True)

    compare_mode = bool(raw_root or compiled_root)
    if compare_mode and (raw_root is None or compiled_root is None):
        print("Both --compare-raw-root and --compare-compiled-root are required for compare mode.")
        return 1

    all_results: list[dict] = []
    all_summaries: list[dict] = []

    for target_agent in agents:
        for mode in modes:
            if compare_mode:
                results = [
                    evaluate_case_compare(
                        case,
                        mode=mode,
                        target_agent=target_agent,
                        raw_candidate_root=raw_root,
                        compiled_candidate_root=compiled_root,
                        bundle_root=bundle_root,
                    )
                    for case in cases
                ]
                summary = summarize_compare(results)
                summary["agent"] = target_agent
                summary["mode"] = mode
                _print_compare_results(results)
                print(json.dumps(summary, indent=2))
                all_results.extend(results)
                all_summaries.append(summary)
                continue

            results = [
                evaluate_case(
                    case,
                    mode=mode,
                    target_agent=target_agent,
                    candidate_root=candidate_root,
                    bundle_root=bundle_root,
                )
                for case in cases
            ]
            summary = summarize(results)
            summary["agent"] = target_agent
            summary["mode"] = mode
            _print_single_results(results)
            print(json.dumps(summary, indent=2))
            all_results.extend(results)
            all_summaries.append(summary)

    if args.out:
        Path(args.out).write_text(json.dumps({"summaries": all_summaries, "results": all_results}, indent=2), encoding="utf-8")

    if compare_mode:
        good = all(summary["dominance_pass_rate"] >= 1.0 for summary in all_summaries)
        return 0 if good else 2

    good = all(summary["tests_pass_rate"] >= 1.0 and summary["average_patch_correctness"] >= 1.0 for summary in all_summaries)
    return 0 if good else 2


if __name__ == "__main__":
    raise SystemExit(main())
