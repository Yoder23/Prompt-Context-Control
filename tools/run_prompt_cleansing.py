from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from context_compiler import compile_agent_package
from context_compiler.handoff import select_handoff_prompt, token_overhead_breakdown
from context_compiler.render import render_agent, render_compact, render_max_savings
from context_compiler.tokenizer import estimate_tokens


def load_prompts(path: Path) -> list[dict]:
    items: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        items.append(json.loads(line))
    return items


def cleanse_prompt(prompt: str, mode: str, agent: str) -> dict:
    package = compile_agent_package(prompt, mode=mode, target_agent=agent)
    agent_text = render_agent(package)
    compact_text = render_compact(package)
    max_savings_text = render_max_savings(package)
    selected_prompt = select_handoff_prompt(prompt, package, strict_dominance=True)
    selected_metrics = token_overhead_breakdown(prompt, selected_prompt)
    return {
        "raw_tokens": selected_metrics["raw_tokens"],
        "agent_tokens": estimate_tokens(agent_text),
        "compact_tokens": estimate_tokens(compact_text),
        "max_savings_tokens": estimate_tokens(max_savings_text),
        "selected_tokens": selected_metrics["full_output_tokens"],
        "metadata_tokens": selected_metrics["metadata_tokens"],
        "structural_overhead_tokens": selected_metrics["structural_overhead_tokens"],
        "token_delta": selected_metrics["token_delta"],
        "token_ratio": selected_metrics["token_ratio"],
        "dominance_pass": selected_metrics["dominance_pass"],
        "status": package.status.value,
        "package_type": package.package_type.value,
        "agent_prompt": agent_text,
        "compact_prompt": compact_text,
        "max_savings_prompt": max_savings_text,
        "selected_prompt": selected_prompt,
    }


def run_dataset(prompts_path: Path, mode: str, agent: str) -> dict:
    prompts = load_prompts(prompts_path)
    results: list[dict] = []
    for item in prompts:
        cleaned = cleanse_prompt(item["prompt"], mode=mode, agent=agent)
        results.append({"id": item["id"], **cleaned})

    n = max(1, len(results))
    status_breakdown: dict[str, dict[str, float]] = {}
    for row in results:
        status = row["status"]
        bucket = status_breakdown.setdefault(status, {"count": 0, "avg_selected_tokens": 0.0, "avg_token_ratio": 0.0})
        bucket["count"] += 1
        bucket["avg_selected_tokens"] += float(row["selected_tokens"])
        bucket["avg_token_ratio"] += float(row["token_ratio"])
    for bucket in status_breakdown.values():
        count = max(1, int(bucket["count"]))
        bucket["avg_selected_tokens"] = round(bucket["avg_selected_tokens"] / count, 2)
        bucket["avg_token_ratio"] = round(bucket["avg_token_ratio"] / count, 3)

    summary = {
        "count": len(results),
        "avg_raw_tokens": round(sum(r["raw_tokens"] for r in results) / n, 2),
        "avg_agent_tokens": round(sum(r["agent_tokens"] for r in results) / n, 2),
        "avg_compact_tokens": round(sum(r["compact_tokens"] for r in results) / n, 2),
        "avg_max_savings_tokens": round(sum(r["max_savings_tokens"] for r in results) / n, 2),
        "avg_selected_tokens": round(sum(r["selected_tokens"] for r in results) / n, 2),
        "avg_metadata_tokens": round(sum(r["metadata_tokens"] for r in results) / n, 2),
        "avg_structural_overhead_tokens": round(sum(r["structural_overhead_tokens"] for r in results) / n, 2),
        "strict_dominance_pass_rate": round(sum(1 for r in results if r["dominance_pass"]) / n, 3),
        "status_breakdown": status_breakdown,
    }
    return {"summary": summary, "results": results}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run CAC prompt cleansing across mixed prompt types.")
    parser.add_argument("--input", default="external_validation/universal_prompts/prompts.jsonl")
    parser.add_argument("--mode", default="balanced")
    parser.add_argument("--agent", default="codex")
    parser.add_argument("--out", default="external_validation/universal_prompts/cleaned_results.json")
    args = parser.parse_args()

    data = run_dataset(ROOT / args.input, mode=args.mode, agent=args.agent)
    Path(ROOT / args.out).write_text(json.dumps(data, indent=2), encoding="utf-8")

    print(json.dumps(data["summary"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
