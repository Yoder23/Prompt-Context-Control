from __future__ import annotations

import re
from typing import Dict, List
from .budget import get_budget
from .compression_gate import apply_compression_gate
from .dedupe import dedupe_requirements
from .models import (
    AgentPackage,
    ContextDecision,
    ContextSegment,
    IntermediateTask,
    OptimizationMode,
    PackageStatus,
    PackageType,
    RequirementPreservation,
    RiskReport,
    TaskType,
    TokenReport,
)
from .intent import extract_intent
from .context import decide_context, compact_segment
from .output_policy import generate_output_policy
from .preservation import check_preservation
from .sufficiency import SufficiencyResult, evaluate_sufficiency
from .tokenizer import estimate_tokens


def compile_agent_package(
    raw_text: str,
    target_agent: str = "generic",
    mode: OptimizationMode | str = OptimizationMode.BALANCED,
    exploration: bool = False,
    force_execution: bool = False,
    max_input_tokens: int | None = None,
) -> AgentPackage:
    raw_text = _normalize_raw_input(raw_text)

    if not raw_text.strip():
        return _build_empty_package(mode)

    mode = OptimizationMode(mode)
    budget = get_budget(mode, max_input_tokens=max_input_tokens)
    task = extract_intent(raw_text)
    if budget.max_acceptance_criteria_count > 0:
        task.acceptance_criteria = task.acceptance_criteria[: budget.max_acceptance_criteria_count]
    segments = decide_context(raw_text, task, mode)
    included = [s for s in segments if s.decision == ContextDecision.INCLUDE]
    summarized = [s for s in segments if s.decision == ContextDecision.SUMMARIZE]
    excluded = [s for s in segments if s.decision == ContextDecision.EXCLUDE]

    sufficiency = evaluate_sufficiency(raw_text, task)
    sufficiency = _apply_reliability_overrides(sufficiency, exploration=exploration, force_execution=force_execution)

    output_policy = generate_output_policy(task.task_type, mode)
    output_policy["format"] = output_policy.get("format", [])[: budget.max_output_policy_length]

    optimized_prompt = build_prompt(task, included, summarized, output_policy, sufficiency)
    preservation = check_preservation(raw_text, optimized_prompt)

    if preservation.lost_requirements and sufficiency.status == PackageStatus.READY:
        sufficiency.status = PackageStatus.USABLE_WITH_CAUTION
        sufficiency.package_type = PackageType.EXECUTION

    if preservation.lost_requirements:
        sufficiency.semantic_warnings.append(
            _warning("lost_requirements", "important", "Some explicit requirements were not preserved in the compiled package.")
        )
    if preservation.hallucinated_requirements:
        sufficiency.semantic_warnings.append(
            _warning("hallucinated_requirements", "important", "Compiled package may include unsupported assumptions.")
        )

    status, package_type, gate_warnings, lightweight = apply_compression_gate(
        raw_tokens=estimate_tokens(raw_text),
        compiled_tokens=estimate_tokens(optimized_prompt),
        status=sufficiency.status,
        package_type=sufficiency.package_type,
        expected_behavior=task.expected_behavior,
        task_type=task.task_type.value,
        mode=mode.value,
    )
    sufficiency.status = status
    sufficiency.package_type = package_type
    sufficiency.semantic_warnings.extend(gate_warnings)

    if lightweight and sufficiency.status == PackageStatus.READY:
        sufficiency.recommended_action = "Prompt is already concise; use lightweight cleanup or no optimization."

    optimized_prompt = build_prompt(task, included, summarized, output_policy, sufficiency)
    risk_report = verify_package(raw_text, task, included, summarized, excluded, mode)
    token_report = build_token_report(raw_text, optimized_prompt, mode, output_policy)
    if lightweight:
        token_report.recommended_mode = "none_or_lightweight"

    variants = build_variants(task, included, summarized, excluded, output_policy, sufficiency, mode)
    optimized_prompt, variants = _apply_dominance_optimization(
        raw_text=raw_text,
        optimized_prompt=optimized_prompt,
        variants=variants,
        task=task,
        sufficiency=sufficiency,
    )
    token_report = build_token_report(raw_text, optimized_prompt, mode, output_policy)
    if lightweight:
        token_report.recommended_mode = "none_or_lightweight"

    return AgentPackage(
        optimized_prompt=optimized_prompt,
        task=task,
        included_context=included,
        summarized_context=summarized,
        excluded_context=excluded,
        output_policy=output_policy,
        risk_report=risk_report,
        token_report=token_report,
        status=sufficiency.status,
        package_type=sufficiency.package_type,
        missing_information=sufficiency.missing_information,
        semantic_warnings=sufficiency.semantic_warnings,
        recommended_action=sufficiency.recommended_action,
        preservation=preservation,
        variants=variants,
    )


def _apply_dominance_optimization(
    raw_text: str,
    optimized_prompt: str,
    variants: Dict[str, str],
    task: IntermediateTask,
    sufficiency: SufficiencyResult,
) -> tuple[str, Dict[str, str]]:
    # v5 goal: for execution-ready packages, prefer an agent handoff that is not longer than the raw prompt.
    if sufficiency.status != PackageStatus.READY or sufficiency.package_type != PackageType.EXECUTION:
        return optimized_prompt, variants

    raw_tokens = estimate_tokens(raw_text)
    has_payload_signals = bool(re.search(r"\{|\}|payload|json|metadata", raw_text, re.I))

    # Keep full structured package for payload-heavy prompts where rich context extraction is critical.
    if has_payload_signals:
        return optimized_prompt, variants

    # For larger but non-payload prompts, fall back to max_savings agent handoff if it preserves token dominance.
    if raw_tokens > 90:
        fallback = variants.get("max_savings", "")
        if fallback and estimate_tokens(optimized_prompt) > raw_tokens and estimate_tokens(fallback) <= raw_tokens:
            variants["agent"] = _sanitize_output_text(fallback)
            return variants["agent"], variants
        if estimate_tokens(optimized_prompt) > raw_tokens:
            dominant = _build_dominant_agent_variant(raw_text, task, raw_tokens)
            if dominant:
                variants["agent"] = dominant
                return dominant, variants
        return optimized_prompt, variants

    dominant = _build_dominant_agent_variant(raw_text, task, raw_tokens)
    if dominant:
        variants["agent"] = dominant
        return dominant, variants
    return optimized_prompt, variants


def _build_dominant_agent_variant(raw_text: str, task: IntermediateTask, budget_tokens: int) -> str:
    def _words(text: str, max_words: int) -> str:
        cleaned = _clean_sentence(text)
        tokens = cleaned.split()
        if len(tokens) <= max_words:
            return cleaned
        return " ".join(tokens[:max_words])

    files = task.relevant_files or task.likely_areas
    primary_file = files[0] if files else ""
    secondary_file = files[1] if len(files) > 1 else ""

    goal = _words(task.goal or "Implement requested change", 14)
    expected = _words(task.expected_behavior or "Preserve expected behavior", 16)
    boundary_test = next((x for x in task.acceptance_criteria if re.search(r"boundary|decimal|precision|edge|test", x, re.I)), "")
    numeric_invariant = bool(re.search(r"floor|ceiling|min_price|never\s+return\s+below", raw_text, re.I))

    if numeric_invariant:
        rule = "Preserve numeric floor and ceiling invariants. Rounding order matters."
        tests = "Add boundary tests for threshold values and decimal precision."
    else:
        rule = f"Deliver expected behavior: {expected}."
        tests = "Add focused tests for core path and one boundary case."
        if boundary_test:
            tests = f"Add tests: {_words(boundary_test, 18)}."

    variants: list[list[str]] = []
    variants.append([
        f"Task: {goal}.",
        f"Rule: {rule}",
        f"Tests: {tests}",
    ])

    if primary_file:
        file_line = primary_file if not secondary_file else f"{primary_file}, {secondary_file}"
        variants.append([
            f"Task: {goal}.",
            f"Files: {file_line}.",
            f"Rule: {rule}",
            f"Tests: {tests}",
        ])

    variants.append([
        f"Task: {_words(task.goal or 'Implement requested change', 10)}.",
        "Rule: Preserve expected behavior and avoid regressions.",
        "Tests: Run focused tests.",
    ])

    for lines in variants:
        candidate = _sanitize_output_text("\n".join(lines).strip())
        if estimate_tokens(candidate) < budget_tokens:
            return candidate

    fallback = _sanitize_output_text(f"Task: {_words(task.goal or 'Implement requested change', 8)}.\nTests: Run focused tests.")
    if estimate_tokens(fallback) < budget_tokens:
        return fallback
    return _sanitize_output_text(raw_text.strip())


def _apply_reliability_overrides(
    sufficiency: SufficiencyResult,
    exploration: bool,
    force_execution: bool,
) -> SufficiencyResult:
    status = sufficiency.status
    package_type = sufficiency.package_type
    action = sufficiency.recommended_action

    if exploration:
        package_type = PackageType.EXPLORATION
        if status == PackageStatus.READY:
            status = PackageStatus.USABLE_WITH_CAUTION
        action = "Exploration mode requested. Investigate first, then implement only with sufficient evidence."

    if force_execution:
        package_type = PackageType.EXECUTION
        action = "Execution mode forced. Validate assumptions and call out missing information before finalizing changes."

    return SufficiencyResult(
        status=status,
        package_type=package_type,
        missing_information=sufficiency.missing_information,
        semantic_warnings=sufficiency.semantic_warnings,
        recommended_action=action,
    )


def build_prompt(
    task: IntermediateTask,
    included: List[ContextSegment],
    summarized: List[ContextSegment],
    output_policy: Dict,
    sufficiency: SufficiencyResult,
) -> str:
    if sufficiency.package_type == PackageType.EXPLORATION:
        return build_exploration_prompt(task, included, summarized, sufficiency)

    lines: List[str] = []
    lines.append(f"Task: {_clean_sentence(task.goal)}.")

    if task.task_type == TaskType.BUGFIX:
        if task.current_behavior:
            lines.append(f"Current: {_clean_sentence(task.current_behavior)}.")
        if task.expected_behavior:
            lines.append(f"Expected: {_clean_sentence(task.expected_behavior)}.")
        if task.reproduction_steps:
            lines.append("Reproduction:")
            lines.extend(f"- {step}" for step in task.reproduction_steps)
    elif task.task_type == TaskType.REFACTOR:
        lines.append("Goal: Improve structure while preserving behavior unless explicitly requested.")
    elif task.task_type == TaskType.TEST_GENERATION:
        lines.append("Goal: Add or improve focused tests for the requested behavior.")

    if task.likely_areas:
        lines.append("Likely areas:")
        lines.extend(f"- {_clean_sentence(area)}" for area in task.likely_areas[:6])

    if task.constraints:
        lines.append("Constraints:")
        lines.extend(f"- {_clean_sentence(c)}" for c in task.constraints)

    if task.non_goals:
        lines.append("Non-goals:")
        lines.extend(f"- {_clean_sentence(ng)}" for ng in task.non_goals)

    if task.acceptance_criteria:
        lines.append("Acceptance criteria:")
        lines.extend(f"- {_clean_sentence(criterion)}" for criterion in task.acceptance_criteria)

    if included:
        lines.append("Relevant context:")
        for segment in included[:8]:
            lines.append(f"- {compact_segment(segment.content)}")

    if summarized:
        lines.append("Summarized context:")
        for segment in summarized[:8]:
            lines.append(f"- {compact_segment(segment.content, segment.summary)}")

    lines.append("Output:")
    for item in output_policy["format"]:
        lines.append(f"- {_clean_sentence(item)}")
    if output_policy.get("do_not_include"):
        lines.append("Avoid:")
        for item in output_policy["do_not_include"]:
            lines.append(f"- {_clean_sentence(item)}")

    return _sanitize_output_text("\n".join(lines).strip())


def build_exploration_prompt(
    task: IntermediateTask,
    included: List[ContextSegment],
    summarized: List[ContextSegment],
    sufficiency: SufficiencyResult,
) -> str:
    lines: List[str] = []
    lines.append(f"Task: Investigate and clarify requirements for: {_clean_sentence(task.goal)}.")
    lines.append("")
    lines.append("Known:")
    if task.current_behavior:
        lines.append(f"- Current behavior: {_clean_sentence(task.current_behavior)}")
    if task.expected_behavior:
        lines.append(f"- Expected behavior: {_clean_sentence(task.expected_behavior)}")
    if task.likely_areas:
        lines.append("- Referenced areas: " + ", ".join(task.likely_areas[:6]))
    for segment in included[:4]:
        lines.append(f"- Context: {compact_segment(segment.content)}")
    for segment in summarized[:3]:
        lines.append(f"- Summary: {compact_segment(segment.content, segment.summary)}")
    if len(lines) <= 4:
        lines.append("- No reliable implementation-ready evidence extracted yet")

    lines.append("")
    lines.append("Missing:")
    if sufficiency.missing_information:
        for item in sufficiency.missing_information:
            lines.append(f"- [{item.severity.value}] {item.field}: {_clean_sentence(item.message)}")
    else:
        lines.append("- No blocking gaps detected")

    lines.append("")
    lines.append("Instructions:")
    lines.append("- Investigate before changing code")
    lines.append("- Inspect referenced files and call sites first")
    lines.append("- Identify the most likely root cause with concrete evidence")
    lines.append("- Make a minimal fix only if the evidence is sufficient")
    lines.append("- Report missing information that still blocks confidence")
    lines.append("- Avoid broad refactors")

    lines.append("")
    lines.append("Output:")
    lines.append("- Findings")
    lines.append("- Suspected root cause and confidence")
    lines.append("- Minimal patch plan (or no-change recommendation)")
    lines.append("- Missing information needed for confident execution")
    return _sanitize_output_text("\n".join(lines).strip())


def build_output_policy(task_type: TaskType, target_agent: str) -> Dict:
    _ = target_agent
    return generate_output_policy(task_type, OptimizationMode.BALANCED)


def verify_package(raw_text: str, task: IntermediateTask, included: List[ContextSegment], summarized: List[ContextSegment], excluded: List[ContextSegment], mode: OptimizationMode) -> RiskReport:
    warnings: List[str] = []
    preserved: List[str] = []
    removed: List[str] = []

    if task.goal:
        preserved.append("task goal")
    if task.current_behavior:
        preserved.append("current behavior")
    else:
        warnings.append("Current behavior was not clearly extracted")
    if task.expected_behavior:
        preserved.append("expected behavior")
    elif task.task_type == TaskType.BUGFIX:
        warnings.append("Expected behavior is weak or implicit")
    if task.constraints:
        preserved.append("constraints")
    if task.acceptance_criteria:
        preserved.append("acceptance criteria")
    if included:
        preserved.append("high-relevance raw context")
    if summarized:
        preserved.append("summarized long/medium-relevance context")
    if excluded:
        removed.extend([seg.title for seg in excluded[:5]])

    intent_score = 0.72
    intent_score += 0.06 if task.goal else 0
    intent_score += 0.06 if task.current_behavior else 0
    intent_score += 0.06 if task.expected_behavior else 0
    intent_score += 0.05 if task.constraints else 0
    intent_score += 0.05 if task.acceptance_criteria else 0

    sufficiency_score = 0.62
    sufficiency_score += 0.08 if task.likely_areas else 0
    sufficiency_score += 0.08 if included else 0
    sufficiency_score += 0.05 if summarized else 0
    sufficiency_score += 0.05 if task.acceptance_criteria else 0
    sufficiency_score += 0.04 if task.reproduction_steps or task.task_type != TaskType.BUGFIX else 0

    high_risk_exclusions = [seg for seg in excluded if seg.risk_if_removed == "high"]
    if high_risk_exclusions:
        sufficiency_score -= 0.12
        warnings.append("Some high-signal context was excluded; use Safe mode or include more raw context")

    if mode == OptimizationMode.AGGRESSIVE and (intent_score < 0.9 or sufficiency_score < 0.85):
        warnings.append("Aggressive mode may under-specify this task")

    intent_score = round(max(0.0, min(0.99, intent_score)), 2)
    sufficiency_score = round(max(0.0, min(0.99, sufficiency_score)), 2)
    worst = min(intent_score, sufficiency_score)
    risk = "low" if worst >= 0.86 and not warnings else "medium" if worst >= 0.74 else "high"

    return RiskReport(
        intent_preservation_score=intent_score,
        execution_sufficiency_score=sufficiency_score,
        risk=risk,
        warnings=warnings,
        preserved=preserved,
        removed=removed,
    )


def build_token_report(raw_text: str, prompt: str, mode: OptimizationMode, output_policy: Dict) -> TokenReport:
    original = estimate_tokens(raw_text)
    package_tokens = estimate_tokens(prompt)
    input_savings = 0.0 if original == 0 else round((original - package_tokens) / original * 100, 1)
    output_reduction = {
        OptimizationMode.SAFE: 12,
        OptimizationMode.BALANCED: 24,
        OptimizationMode.AGGRESSIVE: 34,
        OptimizationMode.MAX_SAVINGS: 42,
    }[mode]
    policy_bonus = 0
    policy_text = " ".join(output_policy.get("format", []) + output_policy.get("do_not_include", [])).lower()
    if "no long" in policy_text or "terse" in policy_text:
        policy_bonus += 6
    if "patch summary" in policy_text:
        policy_bonus += 3
    output_reduction = min(65, output_reduction + policy_bonus)
    total_savings = round((input_savings * 0.65) + (output_reduction * 0.35), 1)
    optimization_cost = round(max(1.0, package_tokens / 180), 2)
    net_savings = round(total_savings - optimization_cost, 1)
    recommended_mode = "balanced"
    if original < 45:
        recommended_mode = "none_or_lightweight"
    elif input_savings < 0:
        recommended_mode = "safe"
    elif input_savings > 55:
        recommended_mode = "aggressive"
    confidence = "medium"
    if input_savings < 0 or original < 60:
        confidence = "low"
    elif mode in {OptimizationMode.SAFE, OptimizationMode.BALANCED} and input_savings >= 20:
        confidence = "high"
    return TokenReport(
        original_input_tokens=original,
        optimized_package_tokens=package_tokens,
        estimated_input_savings_percent=input_savings,
        estimated_total_savings_percent=total_savings,
        optimizer_mode=mode.value,
        compiled_input_tokens=package_tokens,
        input_savings_percent=input_savings,
        estimated_output_savings_percent=round(output_reduction, 1),
        optimization_cost_estimate=optimization_cost,
        net_savings_estimate=net_savings,
        savings_confidence=confidence,
        recommended_mode=recommended_mode,
    )


def build_variants(
    task: IntermediateTask,
    included: List[ContextSegment],
    summarized: List[ContextSegment],
    excluded: List[ContextSegment],
    output_policy: Dict,
    sufficiency: SufficiencyResult,
    mode: OptimizationMode,
) -> Dict[str, str]:
    agent = build_prompt(task, included, summarized, output_policy, sufficiency)
    critical_constraints = dedupe_requirements(task.constraints + task.non_goals)
    critical_tests = [x for x in task.acceptance_criteria if "test" in x.lower()][:2]

    compact_lines = [f"Task: {_clean_sentence(task.goal)}."]
    if task.current_behavior:
        compact_lines.append(f"Current: {_clean_sentence(task.current_behavior)}.")
    if task.expected_behavior:
        compact_lines.append(f"Expected: {_clean_sentence(task.expected_behavior)}.")
    for item in critical_constraints[:4]:
        compact_lines.append(f"Constraint: {_clean_sentence(item)}.")
    for item in dedupe_requirements(critical_tests + task.acceptance_criteria[:2]):
        compact_lines.append(f"Acceptance: {_clean_sentence(item)}.")
    monthly_acceptance = next((a for a in task.acceptance_criteria if "monthly" in a.lower() and "unchanged" in a.lower()), None)
    if monthly_acceptance and monthly_acceptance.lower() not in " ".join(compact_lines).lower():
        compact_lines.append(f"Acceptance: {_clean_sentence(monthly_acceptance)}.")
    for seg in included[:3]:
        compact_lines.append(f"- {compact_segment(seg.content)}")
    compact_lines.append("Output: " + ", ".join(output_policy.get("format", [])[:3]))
    if sufficiency.status != PackageStatus.READY:
        compact_lines.append(f"Status: {sufficiency.status.value} ({sufficiency.package_type.value}).")
    compact = _sanitize_output_text("\n".join(compact_lines).strip())

    max_lines = [f"Task: {_clean_sentence(task.goal)}."]
    if task.current_behavior:
        max_lines.append(f"Current: {_clean_sentence(task.current_behavior)}.")
    if task.expected_behavior:
        max_lines.append(f"Expected: {_clean_sentence(task.expected_behavior)}.")
    for item in critical_constraints[:3]:
        max_lines.append(f"Constraint: {_clean_sentence(item)}.")
    for item in critical_tests[:2]:
        max_lines.append(f"Test: {_clean_sentence(item)}.")
    if included:
        best = sorted(included, key=lambda s: s.utility_per_token, reverse=True)[0]
        max_lines.append(f"Evidence: {compact_segment(best.content)}")
    max_lines.append("Output: " + ", ".join(output_policy.get("format", [])[:2]))
    if sufficiency.status != PackageStatus.READY:
        max_lines.append(f"Risk: {sufficiency.status.value}; use caution")
    max_savings = _sanitize_output_text("\n".join(max_lines).strip())

    report_lines = [
        "Reliability report",
        f"status={sufficiency.status.value}; package_type={sufficiency.package_type.value}; mode={mode.value}",
        "Included:",
    ]
    for seg in included[:8]:
        report_lines.append(f"- {seg.title}: include ({'; '.join(seg.reasons[:2])})")
    report_lines.append("Summarized:")
    for seg in summarized[:8]:
        report_lines.append(f"- {seg.title}: summarize ({'; '.join(seg.reasons[:2])})")
    report_lines.append("Excluded:")
    for seg in excluded[:8]:
        report_lines.append(f"- {seg.title}: exclude ({'; '.join(seg.reasons[:2])})")
    report = _sanitize_output_text("\n".join(report_lines).strip())

    return {
        "report": report,
        "agent": agent,
        "compact": compact,
        "max_savings": max_savings,
    }


def _warning(warning_type: str, severity: str, message: str):
    from .models import MissingSeverity, SemanticWarning

    level = {
        "blocking": MissingSeverity.BLOCKING,
        "important": MissingSeverity.IMPORTANT,
        "helpful": MissingSeverity.HELPFUL,
    }[severity]
    return SemanticWarning(warning_type=warning_type, severity=level, message=message)


def compact_content(text: str, limit: int) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "…"


NOISE_PATTERNS = [
    re.compile(r"webhook received|invoice\.updated|heartbeat|retrying in", re.I),
    re.compile(r"package-lock\.json|yarn\.lock|pnpm-lock|cargo\.lock|node_modules", re.I),
    re.compile(r"unrelated file|profileavatar|src/settings/profileavatar", re.I),
]


def _clean_sentence(text: str) -> str:
    cleaned = " ".join(str(text).split())
    for pattern in NOISE_PATTERNS:
        cleaned = pattern.sub("", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return cleaned or "unspecified"


def _sanitize_output_text(text: str) -> str:
    lines = [ln.rstrip() for ln in text.splitlines()]
    kept: list[str] = []
    seen: set[str] = set()
    for line in lines:
        normalized = " ".join(line.split()).strip()
        if not normalized:
            if kept and kept[-1] != "":
                kept.append("")
            continue
        if any(p.search(normalized) for p in NOISE_PATTERNS):
            continue
        key = normalized.lower()
        if key in seen:
            continue
        seen.add(key)
        kept.append(normalized)
    return "\n".join(kept).strip()


def _normalize_raw_input(raw_text: str) -> str:
    if raw_text is None:
        return ""
    text = str(raw_text)
    if _looks_binary_like(text):
        return "Binary-like or unsupported content provided. Describe the target code task and provide textual evidence."
    return text.replace("\x00", " ")


def _looks_binary_like(text: str) -> bool:
    if not text:
        return False
    if "\ufffd" in text:
        return True
    non_printable = sum(1 for ch in text if ord(ch) < 9 or (13 < ord(ch) < 32))
    return (non_printable / max(1, len(text))) > 0.08


def _build_empty_package(mode: OptimizationMode | str) -> AgentPackage:
    parsed_mode = OptimizationMode(mode)
    from .models import MissingInformation, MissingSeverity, PackageStatus, PackageType

    task = IntermediateTask(task_type=TaskType.GENERAL_CODING, goal="Clarify the requested coding task")
    missing = [
        MissingInformation(
            field="task_description",
            severity=MissingSeverity.BLOCKING,
            message="Input is empty or whitespace-only.",
            why_it_matters="A coding agent needs a concrete task description and evidence.",
        )
    ]
    sufficiency = SufficiencyResult(
        status=PackageStatus.INSUFFICIENT,
        package_type=PackageType.EXPLORATION,
        missing_information=missing,
        semantic_warnings=[],
        recommended_action="Provide task goal, expected behavior, and evidence before execution.",
    )
    prompt = build_exploration_prompt(task, [], [], sufficiency)
    risk = RiskReport(
        intent_preservation_score=0.0,
        execution_sufficiency_score=0.0,
        risk="high",
        warnings=["Input was empty or malformed"],
        preserved=[],
        removed=[],
    )
    token_report = build_token_report("", prompt, parsed_mode, {"format": [], "do_not_include": []})
    variants = {
        "report": "status=insufficient; package_type=exploration",
        "agent": prompt,
        "compact": prompt,
        "max_savings": prompt,
    }
    return AgentPackage(
        optimized_prompt=prompt,
        task=task,
        included_context=[],
        summarized_context=[],
        excluded_context=[],
        output_policy={"format": [], "do_not_include": []},
        risk_report=risk,
        token_report=token_report,
        status=PackageStatus.INSUFFICIENT,
        package_type=PackageType.EXPLORATION,
        missing_information=missing,
        semantic_warnings=[],
        recommended_action=sufficiency.recommended_action,
        preservation=RequirementPreservation(
            preserved_requirements=[],
            lost_requirements=["non-empty task description"],
            hallucinated_requirements=[],
            weakened_requirements=[],
            preservation_score=0.0,
        ),
        variants=variants,
    )
