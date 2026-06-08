from __future__ import annotations

import re

from .models import ContextDecision, ContextSegment, IntermediateTask, OptimizationMode, TokenBudget
from .tokenizer import estimate_tokens


def score_context_segment(segment: str, task: IntermediateTask) -> tuple[float, list[str]]:
    lowered = segment.lower()
    score = 0.0
    reasons: list[str] = []

    if re.search(r"\b(typeerror|valueerror|referenceerror|assertionerror|error:|exception|expected .* got .*|failed)\b", lowered):
        score += 5.0
        reasons.append("exact error or mismatch evidence")
    if re.search(r"\b(traceback|stack trace|at .*:\d+)\b", lowered):
        score += 4.0
        reasons.append("stack trace signal")
    if re.search(r"\b(failing test|pytest|jest|assert)\b", lowered):
        score += 3.5
        reasons.append("failing test signal")
    if re.search(r"(?:[\w.-]+/)+[\w.-]+\.[A-Za-z0-9]+", segment):
        score += 3.0
        reasons.append("relevant file path")
    if re.search(r"\b(function|component|class|def |export |const )\b", segment):
        score += 2.4
        reasons.append("code symbol signal")
    if re.search(r"\b(repro|reproduction|steps to reproduce|step \d+)\b", lowered):
        score += 2.4
        reasons.append("reproduction details")
    if "old failed attempt" in lowered or "revert that approach" in lowered:
        score += 1.8
        reasons.append("failed attempt lesson")
    if re.search(r'"(plan|renewalDate|annualRenewalDate|billingCycle|status|amount)"\s*:', segment):
        score += 5.0
        reasons.append("relevant API fields")

    if re.search(r"\b(webhook received|heartbeat|polling|retrying|debug:|info:)\b", lowered):
        score -= 3.5
        reasons.append("repeated operational logs")
    if re.search(r"package-lock\.json|yarn\.lock|pnpm-lock|cargo\.lock|node_modules|dist/|build/", lowered):
        score -= 6.0
        reasons.append("lockfile or generated assets")
    if re.search(r"\bunrelated file\b|\bprofileavatar\b|\breadme\b", lowered):
        score -= 4.0
        reasons.append("likely unrelated context")

    if len(segment.splitlines()) > 40 and score < 6.0:
        score -= 2.0
        reasons.append("long context with limited signal density")

    if task.target_area and task.target_area.lower() in lowered:
        score += 1.6
        reasons.append("matches normalized target area")

    return score, reasons


def enrich_segment(segment: ContextSegment, task: IntermediateTask, mode: OptimizationMode | str, budget: TokenBudget) -> ContextSegment:
    parsed_mode = OptimizationMode(mode)
    utility_score, reasons = score_context_segment(segment.content, task)
    token_cost = max(1, segment.token_estimate or estimate_tokens(segment.content))
    utility_per_token = utility_score / token_cost

    if utility_per_token >= budget.include_threshold:
        decision = ContextDecision.INCLUDE
    elif utility_per_token >= budget.summarize_threshold:
        decision = ContextDecision.SUMMARIZE
    else:
        decision = ContextDecision.EXCLUDE

    if parsed_mode == OptimizationMode.SAFE and decision == ContextDecision.EXCLUDE and utility_score > 0:
        decision = ContextDecision.SUMMARIZE
    if parsed_mode == OptimizationMode.MAX_SAVINGS and decision == ContextDecision.INCLUDE and token_cost > budget.max_raw_context_tokens // 3:
        decision = ContextDecision.SUMMARIZE

    segment.utility_score = round(utility_score, 2)
    segment.token_cost = token_cost
    segment.utility_per_token = round(utility_per_token, 4)
    segment.decision = decision
    segment.reasons = reasons or segment.reasons
    return segment
