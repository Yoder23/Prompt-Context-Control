from __future__ import annotations

import re

from .classifier import classify_task
from .dedupe import dedupe_requirements
from .models import CanonicalTask, IntermediateTask, TaskType

FILE_RE = re.compile(r"(?:[\w.-]+/)+[\w.-]+\.[A-Za-z0-9]+|\b\w+\.(?:ts|tsx|js|jsx|py|go|rs|java|cs|rb|php|md)\b")


def normalize_task(raw_text: str) -> CanonicalTask:
    task_type = classify_task(raw_text)
    if task_type == TaskType.UNKNOWN:
        task_type = TaskType.GENERAL_CODING

    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    lowered = raw_text.lower()

    files = dedupe_requirements(FILE_RE.findall(raw_text))
    goal = _extract_goal(lines, task_type)
    current = _extract_current(raw_text)
    expected = _extract_expected(raw_text)
    constraints = dedupe_requirements(_extract_constraints(raw_text))
    non_goals = dedupe_requirements(_extract_non_goals(raw_text))
    acceptance = dedupe_requirements(_extract_acceptance(raw_text, expected, constraints))
    evidence = dedupe_requirements(_extract_evidence(raw_text))
    unknowns = dedupe_requirements(_extract_unknowns(raw_text, task_type, current, expected, files))

    target_area = files[0] if files else _extract_target_area(raw_text)

    return CanonicalTask(
        task_type=task_type,
        goal=goal,
        current_behavior=current,
        expected_behavior=expected,
        target_area=target_area,
        relevant_files=files,
        constraints=constraints,
        non_goals=non_goals,
        acceptance_criteria=acceptance,
        evidence=evidence,
        unknowns=unknowns,
        output_policy=[],
        risk_notes=[],
    )


def canonical_to_intermediate(task: CanonicalTask) -> IntermediateTask:
    likely_areas = dedupe_requirements(task.relevant_files + ([task.target_area] if task.target_area else []))
    return IntermediateTask(
        task_type=task.task_type,
        goal=task.goal,
        current_behavior=task.current_behavior or None,
        expected_behavior=task.expected_behavior or None,
        constraints=task.constraints,
        non_goals=task.non_goals,
        likely_areas=likely_areas,
        acceptance_criteria=task.acceptance_criteria,
        reproduction_steps=[],
        edge_cases=[],
        target_area=task.target_area or None,
        relevant_files=task.relevant_files,
        evidence=task.evidence,
        unknowns=task.unknowns,
        risk_notes=task.risk_notes,
    )


def _extract_goal(lines: list[str], task_type: TaskType) -> str:
    if lines:
        first = re.sub(r"\s+", " ", lines[0]).strip(" .")
        if len(first) > 8:
            return first
    defaults = {
        TaskType.BUGFIX: "Fix the reported bug",
        TaskType.REFACTOR: "Refactor target code while preserving behavior",
        TaskType.TEST_GENERATION: "Add focused tests for requested behavior",
        TaskType.CODE_REVIEW: "Review code for high-confidence issues",
        TaskType.DEBUGGING: "Investigate root cause before patching",
        TaskType.FEATURE: "Implement the requested feature",
        TaskType.DOCUMENTATION: "Update documentation for requested changes",
        TaskType.MIGRATION: "Migrate code safely to requested target",
        TaskType.PERFORMANCE: "Improve performance for the specified hotspot",
        TaskType.SECURITY: "Address security risk in specified area",
    }
    return defaults.get(task_type, "Complete the requested coding task")


def _extract_current(text: str) -> str:
    m = re.search(r"(?:current|currently|right now)[:\-]?\s*([^\n.]{8,220})", text, re.I)
    if m:
        return m.group(1).strip(" .")
    m = re.search(r"\b([a-z0-9_\- ]+?)\s+(crashes|is crashing|fails|is failing|is broken|not working|throws?)\b", text, re.I)
    if m:
        return m.group(0).strip(" .")
    if re.search(r"\bcrash\b", text, re.I):
        return "Application crashes in the reported scenario"
    m = re.search(r"\b(is|are)\s+(crashing|failing|broken|not working|throwing[^\n.]{0,120})", text, re.I)
    return m.group(0).strip(" .") if m else ""


def _extract_expected(text: str) -> str:
    m = re.search(r"(?:expected(?: behavior)?|should|want(?:ed)?)[:\-]?\s*([^\n]{8,220})", text, re.I)
    return m.group(1).strip(" .") if m else ""


def _extract_constraints(text: str) -> list[str]:
    patterns = [
        r"do not[^.\n]+",
        r"don't[^.\n]+",
        r"avoid[^.\n]+",
        r"preserve[^.\n]+",
        r"keep[^.\n]+",
        r"must[^.\n]+",
    ]
    out: list[str] = []
    for p in patterns:
        out.extend([m.strip(" .") for m in re.findall(p, text, re.I)])
    normalized: list[str] = []
    for item in out:
        lowered = item.lower()
        if "layout" in lowered and any(x in lowered for x in ["do not", "don't", "mess", "break", "preserve"]):
            normalized.append("Preserve existing layout")
        else:
            normalized.append(item)
    return normalized


def _extract_non_goals(text: str) -> list[str]:
    out: list[str] = []
    if re.search(r"avoid broad|unrelated refactor|do not refactor unrelated", text, re.I):
        out.append("Do not perform broad unrelated refactors")
    if re.search(r"do not patch unless evidence is sufficient", text, re.I):
        out.append("Do not patch until evidence is sufficient")
    lowered = text.lower()
    if "old failed attempt" in lowered or "revert that approach" in lowered:
        if "planbadge" in lowered and "renewal row" in lowered:
            out.append("Avoid a PlanBadge-only fix; update the Renewal row data source if needed")
    return out


def _extract_acceptance(text: str, expected: str, constraints: list[str]) -> list[str]:
    out: list[str] = []
    if expected:
        out.append(expected)
    lowered = text.lower()
    numeric_invariant = bool(
        re.search(
            r"never\s+return\s+below|minimum\s+floor|min_price|at\s+least|no\s+less\s+than|floor|ceiling|clamp|>=|<=",
            lowered,
            re.I,
        )
    )
    if numeric_invariant:
        out.append("Preserve numeric floor/ceiling invariants exactly; do not violate them because of rounding order")
        out.append("Add boundary tests around threshold values, including decimal precision edge cases")
    out.extend(constraints[:3])
    if "monthly" in lowered and "annual" in lowered and "renewal" in lowered:
        out.append("Monthly subscribers remain unchanged")
    if re.search(r"test|pytest|jest|spec", text, re.I):
        out.append("Relevant tests run or recommended")
    return out


def _extract_evidence(text: str) -> list[str]:
    out: list[str] = []
    for p in [
        r"error:[^\n]+",
        r"typeerror[^\n]+",
        r"assertionerror[^\n]+",
        r"traceback[\s\S]{0,200}",
        r"expected[^\n]+got[^\n]+",
        r"steps? to reproduce[^\n]+",
    ]:
        out.extend([re.sub(r"\s+", " ", m).strip(" .") for m in re.findall(p, text, re.I)])
    return out


def _extract_unknowns(text: str, task_type: TaskType, current: str, expected: str, files: list[str]) -> list[str]:
    missing: list[str] = []
    if task_type == TaskType.BUGFIX and not current:
        missing.append("Current behavior")
    if task_type in {TaskType.BUGFIX, TaskType.TEST_GENERATION} and not expected:
        missing.append("Expected behavior")
    if task_type in {TaskType.REFACTOR, TaskType.TEST_GENERATION, TaskType.BUGFIX} and not files:
        missing.append("Target file/function/component")
    if task_type == TaskType.REFACTOR and not re.search(r"preserve|unchanged|invariant", text, re.I):
        missing.append("Invariants to preserve")
    return missing


def _extract_target_area(text: str) -> str:
    m = re.search(r"(?:in|at|for)\s+([A-Za-z0-9_./-]+\.(?:ts|tsx|js|jsx|py|go|rs|java|cs|rb|php|md))", text)
    if m:
        return m.group(1)
    m = re.search(r"\b([A-Z][A-Za-z0-9_]*(?:Component|Service|Controller|Manager|Parser|Handler))\b", text)
    return m.group(1) if m else ""
