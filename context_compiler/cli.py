from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from .compiler import compile_agent_package
from .models import OptimizationMode, PackageStatus
from .render import render_agent, render_compact, render_json, render_markdown, render_max_savings, render_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Context Admission Control: compile messy coding prompts/context into minimal verified agent packages."
    )
    parser.add_argument("input", nargs="?", help="Path to a text file. If omitted, reads stdin.")
    parser.add_argument("--agent", default="generic", help="Target agent preset: generic, claude-code, codex, copilot, cursor, windsurf, aider.")
    parser.add_argument("--mode", choices=[m.value for m in OptimizationMode], default="balanced", help="Optimization mode.")
    parser.add_argument("--format", choices=["report", "agent", "compact", "max_savings", "json", "markdown"], default="agent", help="Output format.")
    parser.add_argument("--out", help="Optional output file path.")
    parser.add_argument("--exploration", action="store_true", help="Force exploration package type even when execution is possible.")
    parser.add_argument("--force-execution", action="store_true", help="Force execution package type even when reliability is insufficient.")
    parser.add_argument("--fail-on-insufficient", action="store_true", help="Exit non-zero when status is insufficient.")
    parser.add_argument("--max-input-tokens", type=int, help="Hard cap for compiled prompt token target.")
    parser.add_argument("--fail-on-lost-requirement", action="store_true", help="Exit non-zero if explicit requirements are lost.")
    parser.add_argument("--fail-on-negative-savings", action="store_true", help="Exit non-zero when compiled package is longer than original input.")
    parser.add_argument("--recommend-mode", action="store_true", help="Print recommended optimization mode to stderr.")
    parser.add_argument("--strict", action="store_true", help="Enable strict CI gate checks.")
    parser.add_argument("--allow-negative-savings", action="store_true", help="Allow negative input savings in strict mode.")
    parser.add_argument("--allow-insufficient", action="store_true", help="Allow insufficient packages in strict mode.")
    parser.add_argument("--fail-on-noise-leak", action="store_true", help="Exit non-zero when raw noise leaks into output variants.")
    args = parser.parse_args(argv)

    raw = Path(args.input).read_text(encoding="utf-8", errors="replace") if args.input else sys.stdin.read()
    package = compile_agent_package(
        raw,
        target_agent=args.agent,
        mode=args.mode,
        exploration=args.exploration,
        force_execution=args.force_execution,
        max_input_tokens=args.max_input_tokens,
    )
    if args.format == "json":
        rendered = render_json(package)
    elif args.format == "report":
        rendered = render_report(package)
    elif args.format == "max_savings":
        rendered = render_max_savings(package)
    elif args.format == "markdown":
        rendered = render_markdown(package)
    elif args.format == "compact":
        rendered = render_compact(package)
    else:
        rendered = render_agent(package)

    if args.out:
        Path(args.out).write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="" if rendered.endswith("\n") else "\n")

    if args.fail_on_insufficient and package.status == PackageStatus.INSUFFICIENT:
        return 2
    if args.fail_on_lost_requirement and package.preservation.lost_requirements:
        return 3
    if args.fail_on_negative_savings and package.token_report.input_savings_percent < 0:
        return 4
    if args.fail_on_noise_leak and _has_noise_leak(package):
        return 5

    if args.strict:
        if package.status == PackageStatus.INSUFFICIENT and not args.allow_insufficient:
            return 10
        if package.preservation.lost_requirements:
            return 11
        if package.token_report.input_savings_percent < 0 and not args.allow_negative_savings:
            return 12
        if _has_noise_leak(package):
            return 13

    if args.recommend_mode:
        print(f"recommended_mode={package.token_report.recommended_mode}", file=sys.stderr)
    return 0


def _has_noise_leak(package) -> bool:
    combined = "\n".join(
        [
            package.optimized_prompt,
            package.variants.get("compact", ""),
            package.variants.get("max_savings", ""),
        ]
    ).lower()
    patterns = [
        r"webhook received",
        r"package-lock\.json|yarn\.lock|pnpm-lock",
        r"unrelated file|profileavatar",
    ]
    for pattern in patterns:
        if re.search(pattern, combined):
            return True
    # Detect repeated log leakage.
    lines = [ln.strip() for ln in combined.splitlines() if ln.strip()]
    if lines:
        counts = {}
        for line in lines:
            counts[line] = counts.get(line, 0) + 1
        if any(count > 1 and ("webhook" in line or "invoice.updated" in line) for line, count in counts.items()):
            return True
    return False


if __name__ == "__main__":
    raise SystemExit(main())
