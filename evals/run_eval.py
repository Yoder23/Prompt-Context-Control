from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from context_compiler import compile_agent_package
from context_compiler.render import render_agent, render_compact, render_max_savings
from context_compiler.tokenizer import estimate_tokens


REQUIRED_FILES = [
    "input.txt",
    "expected_status.txt",
    "expected_package_type.txt",
    "expected_requirements.txt",
    "expected_include.txt",
    "expected_exclude.txt",
    "expected_max_tokens.txt",
]


def _read_lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [ln.strip().lstrip("\ufeff") for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _count_repeated_lines(text: str) -> int:
    counts: dict[str, int] = {}
    for line in [ln.strip().lower() for ln in text.splitlines() if ln.strip()]:
        counts[line] = counts.get(line, 0) + 1
    return sum(count - 1 for line, count in counts.items() if count > 1 and ("webhook" in line or "invoice.updated" in line))


def _has_lockfile_leak(text: str) -> int:
    return 1 if re.search(r"package-lock\.json|yarn\.lock|pnpm-lock|cargo\.lock", text, re.I) else 0


def _has_unrelated_leak(text: str) -> int:
    return 1 if re.search(r"profileavatar|unrelated file", text, re.I) else 0


def _payload_raw_copy_score(text: str) -> float:
    # 1.0 means raw payload likely copied, 0.0 means summarized.
    if "\"subscription\"" in text and "omitted metadata/irrelevant fields" not in text:
        return 1.0
    return 0.0


def evaluate_fixture(path: Path, mode: str = "balanced") -> dict:
    raw = (path / "input.txt").read_text(encoding="utf-8")
    expected_status = (path / "expected_status.txt").read_text(encoding="utf-8").strip().lstrip("\ufeff") if (path / "expected_status.txt").exists() else ""
    expected_package_type = (path / "expected_package_type.txt").read_text(encoding="utf-8").strip().lstrip("\ufeff") if (path / "expected_package_type.txt").exists() else ""
    expected_requirements = _read_lines(path / "expected_requirements.txt")
    expected_include = _read_lines(path / "expected_include.txt")
    expected_exclude = _read_lines(path / "expected_exclude.txt")
    expected_max_tokens = (
        int((path / "expected_max_tokens.txt").read_text(encoding="utf-8").strip().lstrip("\ufeff") or "0")
        if (path / "expected_max_tokens.txt").exists()
        else 0
    )

    package = compile_agent_package(raw, mode=mode)
    agent = render_agent(package)
    compact = render_compact(package)
    max_savings = render_max_savings(package)
    rendered = "\n".join([agent, compact, max_savings])
    include_text = "\n".join(seg.content + "\n" + (seg.summary or "") for seg in package.included_context + package.summarized_context)
    exclude_text = "\n".join(seg.content + "\n" + (seg.summary or "") for seg in package.excluded_context)

    req_hits = [x for x in expected_requirements if x.lower() in rendered.lower()]
    req_hits_max = [x for x in expected_requirements if x.lower() in max_savings.lower()]
    inc_hits = [x for x in expected_include if x.lower() in include_text.lower() or x.lower() in rendered.lower()]
    exc_hits = [x for x in expected_exclude if x.lower() in exclude_text.lower()]

    compact_tokens = estimate_tokens(package.variants.get("compact", render_compact(package)))
    output_policy_len = len(package.output_policy.get("format", []))

    raw_noise_leak_count = sum(1 for p in [r"webhook received", r"invoice\.updated", r"debug:", r"heartbeat"] if re.search(p, rendered, re.I))
    repeated_line_leak_count = _count_repeated_lines(rendered)
    lockfile_leak = _has_lockfile_leak(rendered)
    unrelated_file_leak = _has_unrelated_leak(rendered)
    payload_raw_copy_score = _payload_raw_copy_score(rendered)
    dedupe_score = 1.0 if "please fix checkout crash. please fix checkout crash" not in rendered.lower() else 0.0

    return {
        "fixture": path.name,
        "input_token_reduction": package.token_report.input_savings_percent,
        "requirement_preservation": round(len(req_hits) / max(1, len(expected_requirements)), 2),
        "requirement_presence_score": round(len(req_hits) / max(1, len(expected_requirements)), 2),
        "max_savings_requirement_presence_score": round(len(req_hits_max) / max(1, len(expected_requirements)), 2),
        "lost_requirement_count": len(package.preservation.lost_requirements),
        "hallucinated_requirement_count": len(package.preservation.hallucinated_requirements),
        "include_recall": round(len(inc_hits) / max(1, len(expected_include)), 2),
        "exclude_recall": round(len(exc_hits) / max(1, len(expected_exclude)), 2),
        "compression_ratio": round(package.token_report.compiled_input_tokens / max(1, package.token_report.original_input_tokens), 3),
        "status_accuracy": 1 if not expected_status or package.status.value == expected_status else 0,
        "package_type_accuracy": 1 if not expected_package_type or package.package_type.value == expected_package_type else 0,
        "compact_package_token_count": compact_tokens,
        "output_policy_length": output_policy_len,
        "risk_level": package.risk_report.risk,
        "raw_noise_leak_count": raw_noise_leak_count,
        "repeated_line_leak_count": repeated_line_leak_count,
        "lockfile_leak": lockfile_leak,
        "unrelated_file_leak": unrelated_file_leak,
        "payload_raw_copy_score": payload_raw_copy_score,
        "dedupe_score": dedupe_score,
        "status": package.status.value,
        "expected_status": expected_status,
        "max_tokens_ok": 1 if not expected_max_tokens or package.token_report.compiled_input_tokens <= expected_max_tokens else 0,
    }


def summarize(results: list[dict]) -> dict:
    n = max(1, len(results))

    def avg(key: str) -> float:
        return round(sum(float(r[key]) for r in results) / n, 3)

    return {
        "fixtures": len(results),
        "average_input_reduction": avg("input_token_reduction"),
        "average_requirement_preservation": avg("requirement_preservation"),
        "average_requirement_presence_score": avg("requirement_presence_score"),
        "average_max_savings_requirement_presence_score": avg("max_savings_requirement_presence_score"),
        "average_lost_requirements": avg("lost_requirement_count"),
        "average_hallucinated_requirements": avg("hallucinated_requirement_count"),
        "average_include_recall": avg("include_recall"),
        "average_exclude_recall": avg("exclude_recall"),
        "average_compression_ratio": avg("compression_ratio"),
        "status_accuracy": avg("status_accuracy"),
        "package_type_accuracy": avg("package_type_accuracy"),
        "average_compact_tokens": avg("compact_package_token_count"),
        "average_output_policy_length": avg("output_policy_length"),
        "max_tokens_pass_rate": avg("max_tokens_ok"),
        "raw_noise_leak_count": avg("raw_noise_leak_count"),
        "repeated_line_leak_count": avg("repeated_line_leak_count"),
        "lockfile_leak_rate": avg("lockfile_leak"),
        "unrelated_file_leak_rate": avg("unrelated_file_leak"),
        "payload_raw_copy_score": avg("payload_raw_copy_score"),
        "dedupe_score": avg("dedupe_score"),
    }


def print_table(results: list[dict]) -> None:
    print("fixture | status | expected | input_reduction | preserved | lost | hall | include | exclude | compact_tokens | noise | lock")
    print("-" * 120)
    for r in results:
        print(
            f"{r['fixture']} | {r['status']} | {r['expected_status'] or '-'} | {r['input_token_reduction']} | "
            f"{r['requirement_preservation']} | {r['lost_requirement_count']} | {r['hallucinated_requirement_count']} | "
            f"{r['include_recall']} | {r['exclude_recall']} | {r['compact_package_token_count']} | {r['raw_noise_leak_count']} | {r['lockfile_leak']}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run v4 universal fixture evaluation.")
    parser.add_argument("--fixtures", default="tests/fixtures", help="Fixture root directory")
    parser.add_argument("--mode", default="balanced", choices=["safe", "balanced", "aggressive", "max_savings"])
    parser.add_argument("--baseline", default="evals/baseline_v2.json", help="Baseline JSON to compare against")
    parser.add_argument("--out", help="Optional output JSON path")
    args = parser.parse_args()

    root = ROOT / args.fixtures
    fixtures = sorted([p for p in root.iterdir() if p.is_dir()])
    fixtures = [p for p in fixtures if all((p / name).exists() for name in REQUIRED_FILES)]
    if not fixtures:
        print("No valid fixtures found.")
        return 1

    results = [evaluate_fixture(fx, mode=args.mode) for fx in fixtures]
    summary = summarize(results)

    print_table(results)
    print("\nSummary")
    print(json.dumps(summary, indent=2))

    if args.out:
        Path(args.out).write_text(json.dumps({"summary": summary, "results": results}, indent=2), encoding="utf-8")

    baseline_path = ROOT / args.baseline
    if baseline_path.exists():
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    else:
        baseline = {}

    failures: list[str] = []
    if summary["average_input_reduction"] < float(baseline.get("average_input_reduction", 0.0)):
        failures.append("average input reduction regressed")
    if summary["average_lost_requirements"] > float(baseline.get("average_lost_requirements", 1.0)):
        failures.append("lost requirements increased")
    if summary["average_hallucinated_requirements"] > float(baseline.get("average_hallucinated_requirements", 1.0)):
        failures.append("hallucinated requirements increased")
    if summary["status_accuracy"] < float(baseline.get("status_accuracy", 0.0)):
        failures.append("status accuracy regressed")
    if summary["average_compact_tokens"] > float(baseline.get("average_compact_tokens", 99999)):
        failures.append("compact package is longer than baseline")

    # Absolute safety thresholds.
    if summary["average_requirement_preservation"] < 0.7:
        failures.append("requirement preservation below 0.7")
    if summary["status_accuracy"] < 0.6:
        failures.append("status accuracy below 0.6")
    if summary["lockfile_leak_rate"] > 0:
        failures.append("lockfile leak detected in final packages")
    if summary["unrelated_file_leak_rate"] > 0:
        failures.append("unrelated file leak detected in final packages")
    if summary["repeated_line_leak_count"] > 0.2:
        failures.append("repeated log lines leaked into final packages")
    if summary["average_requirement_presence_score"] < 0.8:
        failures.append("explicit requirements missing from final variants")
    if summary["average_max_savings_requirement_presence_score"] < 0.75:
        failures.append("max_savings dropped critical requirements")
    if summary["payload_raw_copy_score"] > 0.2:
        failures.append("large payloads copied raw instead of summarized")

    if failures:
        print("\nFAILED")
        for fail in failures:
            print(f"- {fail}")
        return 2

    print("\nPASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
