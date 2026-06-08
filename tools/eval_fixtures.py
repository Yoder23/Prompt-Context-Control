from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from context_compiler import compile_agent_package
from context_compiler.models import ContextDecision
from context_compiler.render import render_compact


def _lines(path: Path) -> list[str]:
    return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def evaluate_fixture(fixture: Path) -> dict:
    raw = (fixture / "input.txt").read_text(encoding="utf-8")
    package = compile_agent_package(raw, mode="balanced", target_agent="claude-code")
    rendered = package.optimized_prompt + "\n" + render_compact(package)
    included_text = "\n".join(seg.content + "\n" + (seg.summary or "") for seg in package.included_context + package.summarized_context)
    excluded_text = "\n".join(seg.content + "\n" + (seg.summary or "") for seg in package.excluded_context + package.summarized_context)

    expected_include = _lines(fixture / "expected_include.txt")
    expected_exclude = _lines(fixture / "expected_exclude.txt")
    expected_requirements = _lines(fixture / "expected_requirements.txt")

    include_hits = [x for x in expected_include if x.lower() in included_text.lower() or x.lower() in rendered.lower()]
    exclude_hits = [x for x in expected_exclude if x.lower() in excluded_text.lower()]
    requirement_hits = [x for x in expected_requirements if x.lower() in rendered.lower()]

    return {
        "fixture": fixture.name,
        "input_tokens": package.token_report.original_input_tokens,
        "agent_tokens": package.token_report.optimized_package_tokens,
        "input_savings_percent": package.token_report.estimated_input_savings_percent,
        "expected_include_recall": round(len(include_hits) / max(1, len(expected_include)), 2),
        "expected_exclude_recall": round(len(exclude_hits) / max(1, len(expected_exclude)), 2),
        "requirement_preservation": round(len(requirement_hits) / max(1, len(expected_requirements)), 2),
        "included_count": len(package.included_context),
        "summarized_count": len(package.summarized_context),
        "excluded_count": len(package.excluded_context),
        "risk": package.risk_report.risk,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate CAC fixture behavior.")
    parser.add_argument("fixture", nargs="?", default="fixtures/messy_billing_bug")
    args = parser.parse_args()
    result = evaluate_fixture(ROOT / args.fixture)
    for k, v in result.items():
        print(f"{k}: {v}")
    failed = []
    if result["input_savings_percent"] <= 0:
        failed.append("expected positive token savings")
    if result["expected_include_recall"] < 0.75:
        failed.append("include recall below 0.75")
    if result["expected_exclude_recall"] < 0.67:
        failed.append("exclude recall below 0.67")
    if result["requirement_preservation"] < 0.75:
        failed.append("requirement preservation below 0.75")
    if failed:
        print("FAILED: " + "; ".join(failed))
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
