from __future__ import annotations

import json
from .models import AgentPackage
from .context import compact_segment


def render_report(package: AgentPackage) -> str:
    if package.variants.get("report"):
        return package.variants["report"].strip() + "\n"
    return render_markdown(package)


def render_agent(package: AgentPackage) -> str:
    """Return only the compact agent-ready prompt/package."""
    if package.variants.get("agent"):
        parts = [package.variants["agent"].strip()]
    else:
        parts = [package.optimized_prompt.strip()]

    # v5 dominance mode: keep ready execution handoffs minimal for faster downstream runs.
    if package.status.value == "ready" and package.package_type.value == "execution":
        return "\n".join(parts).strip() + "\n"

    parts.append("")
    parts.append(f"Reliability status: {package.status.value}")
    parts.append(f"Package type: {package.package_type.value}")
    if package.missing_information:
        parts.append("Missing information:")
        for item in package.missing_information:
            parts.append(f"- [{item.severity.value}] {item.field}: {item.message}")
    if package.semantic_warnings:
        parts.append("Semantic warnings:")
        for warning in package.semantic_warnings:
            parts.append(f"- [{warning.severity.value}] {warning.warning_type}: {warning.message}")
    parts.append(f"Recommended action: {package.recommended_action}")
    return "\n".join(parts).strip() + "\n"


def render_compact(package: AgentPackage) -> str:
    """Return an ultra-compact prompt for direct agent calls where token pressure is high."""
    if package.variants.get("compact"):
        return package.variants["compact"].strip() + "\n"

    task = package.task
    parts = [f"Task: {_trim_period(task.goal)}."]
    if task.current_behavior:
        parts.append(f"Current: {_trim_period(task.current_behavior)}.")
    if task.expected_behavior:
        parts.append(f"Expected: {_trim_period(task.expected_behavior)}.")

    context_bits = []
    for seg in package.included_context[:5]:
        context_bits.append(compact_segment(seg.content))
    for seg in package.summarized_context[:5]:
        if seg.summary:
            context_bits.append(compact_segment(seg.content, seg.summary))
    if context_bits:
        parts.append("Context:")
        parts.extend(f"- {_trim_period(bit)}." for bit in context_bits[:7])

    constraints = list(dict.fromkeys(task.constraints + task.non_goals))
    if constraints:
        parts.append("Constraints: " + "; ".join(_trim_period(c) for c in constraints[:5]) + ".")

    if task.acceptance_criteria:
        parts.append("Acceptance: " + "; ".join(_trim_period(c) for c in task.acceptance_criteria[:5]) + ".")

    output = ", ".join(package.output_policy.get("format", [])[:4])
    avoid = ", ".join(package.output_policy.get("do_not_include", [])[:3]).lower()
    if output:
        line = "Output: " + output
        if avoid:
            line += f". Avoid {avoid}"
        parts.append(line + ".")

    missing_count = len(package.missing_information)
    warning_count = len(package.semantic_warnings)
    parts.append(
        f"Reliability: {package.status.value}; type={package.package_type.value}; missing={missing_count}; warnings={warning_count}."
    )
    if package.recommended_action:
        parts.append("Action: " + _one_line(package.recommended_action, 140) + ".")
    return "\n".join(parts).strip() + "\n"


def _trim_period(text: str) -> str:
    return " ".join(str(text).split()).rstrip(". ")


def _one_line(text: str, limit: int) -> str:
    cleaned = _trim_period(text)
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1].rstrip() + "…"


def render_markdown(package: AgentPackage) -> str:
    parts = []
    parts.append("# Agent Package Report")
    parts.append("")
    parts.append("## Agent-Ready Prompt")
    parts.append("```text")
    parts.append(package.optimized_prompt)
    parts.append("```")
    parts.append("")

    parts.append("## Context Decisions")
    parts.append("### Included")
    if package.included_context:
        for seg in package.included_context:
            parts.append(f"- **{seg.title}** ({seg.token_estimate} tokens): {', '.join(seg.reasons)}")
    else:
        parts.append("- None")
    parts.append("")

    parts.append("### Summarized")
    if package.summarized_context:
        for seg in package.summarized_context:
            parts.append(f"- **{seg.title}** ({seg.token_estimate} tokens): {seg.summary}")
    else:
        parts.append("- None")
    parts.append("")

    parts.append("### Excluded")
    if package.excluded_context:
        for seg in package.excluded_context:
            parts.append(f"- **{seg.title}** ({seg.token_estimate} tokens): {', '.join(seg.reasons)}")
    else:
        parts.append("- None")
    parts.append("")

    parts.append("## Risk Report")
    rr = package.risk_report
    parts.append(f"- Intent preservation heuristic: **{rr.intent_preservation_score}**")
    parts.append(f"- Execution sufficiency heuristic: **{rr.execution_sufficiency_score}**")
    parts.append(f"- Risk: **{rr.risk}**")
    if rr.warnings:
        parts.append("- Warnings:")
        for warning in rr.warnings:
            parts.append(f"  - {warning}")
    parts.append(f"- Preserved: {', '.join(rr.preserved) if rr.preserved else 'None'}")
    parts.append(f"- Removed: {', '.join(rr.removed) if rr.removed else 'None'}")
    parts.append("")

    parts.append("## Token Report")
    tr = package.token_report
    parts.append(f"- Original input tokens: **{tr.original_input_tokens}**")
    parts.append(f"- Agent-ready package tokens: **{tr.optimized_package_tokens}**")
    if tr.estimated_input_savings_percent > 0:
        parts.append(f"- Estimated input savings: **{tr.estimated_input_savings_percent}%**")
    elif tr.estimated_input_savings_percent == 0:
        parts.append("- Estimated input savings: **0.0%**")
    else:
        parts.append(f"- Estimated input savings: **{tr.estimated_input_savings_percent}%**")
        parts.append("- Recommendation: **No token optimization recommended for this short/underspecified input; use the compiled package for clarity or switch to agent-only output.**")
    parts.append(f"- Estimated total savings: **{tr.estimated_total_savings_percent}%**")
    parts.append(f"- Mode: **{tr.optimizer_mode}**")
    parts.append("")

    parts.append("## Reliability")
    parts.append(f"- Status: **{package.status.value}**")
    parts.append(f"- Package type: **{package.package_type.value}**")
    if package.missing_information:
        parts.append("### Missing Information")
        for item in package.missing_information:
            parts.append(
                f"- **{item.field}** ({item.severity.value}): {item.message} Why it matters: {item.why_it_matters}"
            )
    else:
        parts.append("### Missing Information")
        parts.append("- None")

    if package.semantic_warnings:
        parts.append("### Semantic Warnings")
        for warning in package.semantic_warnings:
            parts.append(f"- **{warning.warning_type}** ({warning.severity.value}): {warning.message}")
    else:
        parts.append("### Semantic Warnings")
        parts.append("- None")

    parts.append(f"- Recommended action: {package.recommended_action}")
    parts.append("")

    parts.append("## Preservation")
    pv = package.preservation
    parts.append(f"- Preservation score: **{pv.preservation_score}**")
    parts.append(f"- Preserved requirements: {', '.join(pv.preserved_requirements) if pv.preserved_requirements else 'None'}")
    parts.append(f"- Lost requirements: {', '.join(pv.lost_requirements) if pv.lost_requirements else 'None'}")
    parts.append(f"- Hallucinated requirements: {', '.join(pv.hallucinated_requirements) if pv.hallucinated_requirements else 'None'}")
    parts.append(f"- Weakened requirements: {', '.join(pv.weakened_requirements) if pv.weakened_requirements else 'None'}")
    parts.append("")

    return "\n".join(parts)


def render_max_savings(package: AgentPackage) -> str:
    if package.variants.get("max_savings"):
        return package.variants["max_savings"].strip() + "\n"
    return render_compact(package)


def render_json(package: AgentPackage, selected_variant: str | None = None) -> str:
    context = {
        "included": [
            {
                "id": seg.id,
                "title": seg.title,
                "token_estimate": seg.token_estimate,
                "utility_score": seg.utility_score,
                "utility_per_token": seg.utility_per_token,
                "reasons": seg.reasons,
            }
            for seg in package.included_context
        ],
        "summarized": [
            {
                "id": seg.id,
                "title": seg.title,
                "token_estimate": seg.token_estimate,
                "summary": seg.summary or "",
                "utility_score": seg.utility_score,
                "utility_per_token": seg.utility_per_token,
                "reasons": seg.reasons,
            }
            for seg in package.summarized_context
        ],
        "excluded": [
            {
                "id": seg.id,
                "title": seg.title,
                "token_estimate": seg.token_estimate,
                "reasons": seg.reasons,
            }
            for seg in package.excluded_context
        ],
    }
    data = {
        "status": package.status.value,
        "package_type": package.package_type.value,
        "task_type": package.task.task_type.value,
        "prompt_variant": selected_variant or "agent",
        "optimized_prompt": package.optimized_prompt,
        "context": context,
        "missing_information": [
            {
                "field": item.field,
                "severity": item.severity.value,
                "message": item.message,
                "why_it_matters": item.why_it_matters,
            }
            for item in package.missing_information
        ],
        "semantic_warnings": [
            {
                "warning_type": warning.warning_type,
                "severity": warning.severity.value,
                "message": warning.message,
            }
            for warning in package.semantic_warnings
        ],
        "preserved_requirements": package.preservation.preserved_requirements,
        "lost_requirements": package.preservation.lost_requirements,
        "weakened_requirements": package.preservation.weakened_requirements,
        "hallucinated_requirements": package.preservation.hallucinated_requirements,
        "token_report": package.token_report.__dict__,
        "recommended_action": package.recommended_action,
        "risk_report": package.risk_report.__dict__,
        "variants": package.variants,
        "output_policy": package.output_policy,
        # Backward-compatible fields for v1-v3 tests/consumers.
        "task": package.task.__dict__,
        "included_context": [seg.__dict__ for seg in package.included_context],
        "summarized_context": [seg.__dict__ for seg in package.summarized_context],
        "excluded_context": [seg.__dict__ for seg in package.excluded_context],
    }
    return json.dumps(data, indent=2)
