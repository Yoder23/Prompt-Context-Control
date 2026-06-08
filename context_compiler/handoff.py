from __future__ import annotations

from typing import Dict, List

from .models import AgentPackage
from .render import render_agent, render_compact, render_max_savings
from .tokenizer import estimate_tokens


def select_handoff_prompt(raw_prompt: str, package: AgentPackage, strict_dominance: bool = True) -> str:
    raw_tokens = estimate_tokens(raw_prompt)
    candidates = [
        render_agent(package),
        render_max_savings(package),
        render_compact(package),
    ]

    ranked = sorted(_dedupe(candidates), key=estimate_tokens)
    for candidate in ranked:
        candidate_tokens = estimate_tokens(candidate)
        if _dominates(candidate_tokens, raw_tokens, strict_dominance):
            return candidate

    task = package.task
    goal = " ".join(str(task.goal).split())
    expected = " ".join(str(task.expected_behavior or "").split())
    file_hint = task.relevant_files[0] if task.relevant_files else (task.likely_areas[0] if task.likely_areas else "")

    brief = f"Fix: {goal}"
    if file_hint:
        brief += f"; File: {file_hint}"
    if expected:
        brief += f"; Expected: {expected}"
    brief += "; Tests: focused boundary checks"
    if _dominates(estimate_tokens(brief), raw_tokens, strict_dominance):
        return brief

    compact = f"Fix: {goal[:120].rstrip()}"
    if _dominates(estimate_tokens(compact), raw_tokens, strict_dominance):
        return compact

    if file_hint:
        shorter = f"Fix {goal[:70].rstrip()}; File: {file_hint}"
        if _dominates(estimate_tokens(shorter), raw_tokens, strict_dominance):
            return shorter

    minimal = f"Fix {goal[:45].rstrip()}"
    if _dominates(estimate_tokens(minimal), raw_tokens, strict_dominance):
        return minimal

    # Preserve strict dominance guarantee when no synthesized variant can be shorter.
    return raw_prompt.strip()


def token_overhead_breakdown(raw_prompt: str, compiled_prompt: str) -> Dict[str, int | float]:
    raw_tokens = estimate_tokens(raw_prompt)
    full_output_tokens = estimate_tokens(compiled_prompt)
    metadata_tokens = estimate_tokens(_metadata_text(compiled_prompt))
    non_metadata_tokens = max(0, full_output_tokens - metadata_tokens)
    structural_overhead_tokens = max(0, non_metadata_tokens - raw_tokens)
    return {
        "raw_tokens": raw_tokens,
        "full_output_tokens": full_output_tokens,
        "metadata_tokens": metadata_tokens,
        "non_metadata_tokens": non_metadata_tokens,
        "structural_overhead_tokens": structural_overhead_tokens,
        "token_delta": full_output_tokens - raw_tokens,
        "token_ratio": round(full_output_tokens / max(1, raw_tokens), 3),
        "dominance_pass": full_output_tokens <= raw_tokens,
    }


def _metadata_text(compiled_prompt: str) -> str:
    lines = compiled_prompt.splitlines()
    captured: List[str] = []
    in_list_section = False

    for line in lines:
        text = line.strip()
        if not text:
            in_list_section = False
            continue

        if text.startswith(("Reliability status:", "Package type:", "Recommended action:")):
            captured.append(text)
            in_list_section = False
            continue

        if text in {"Missing information:", "Semantic warnings:"}:
            captured.append(text)
            in_list_section = True
            continue

        if in_list_section and text.startswith("- "):
            captured.append(text)
            continue

        in_list_section = False

    return "\n".join(captured).strip()


def _dedupe(values: List[str]) -> List[str]:
    seen = set()
    output: List[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        output.append(value)
    return output


def _dominates(candidate_tokens: int, raw_tokens: int, strict: bool) -> bool:
    if strict:
        return candidate_tokens <= raw_tokens
    return candidate_tokens < raw_tokens
