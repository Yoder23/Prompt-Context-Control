from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List

from .models import (
    IntermediateTask,
    MissingInformation,
    MissingSeverity,
    PackageStatus,
    PackageType,
    SemanticWarning,
    TaskType,
)


GENERIC_EXPECTED_BEHAVIOR = {
    "works correctly",
    "fix the issue",
    "bug is fixed",
    "crash is resolved",
    "works again",
    "correct behavior",
    "expected behavior is restored",
    "behavior is restored",
    "is restored",
}

VAGUE_CURRENT_BEHAVIOR = {
    "broken",
    "not working",
    "acting weird",
    "buggy",
    "failing",
    "crashing",
    "issue happens",
}

FILE_PATH_RE = re.compile(r"(?:[\w.-]+/)+[\w.-]+\.[A-Za-z0-9]+")
CODE_SYMBOL_RE = re.compile(r"\b[A-Z][A-Za-z0-9_]*\b|\b[a-z_][a-z0-9_]*\([^)]*\)", re.I)


@dataclass
class SufficiencyResult:
    status: PackageStatus
    package_type: PackageType
    missing_information: List[MissingInformation] = field(default_factory=list)
    semantic_warnings: List[SemanticWarning] = field(default_factory=list)
    recommended_action: str = ""


def evaluate_sufficiency(raw_text: str, task: IntermediateTask) -> SufficiencyResult:
    missing: List[MissingInformation] = []
    warnings: List[SemanticWarning] = []

    expected_generic = _is_generic_expected(task.expected_behavior)
    if expected_generic:
        warnings.append(
            SemanticWarning(
                warning_type="generic_expected_behavior",
                severity=MissingSeverity.IMPORTANT,
                message="Expected behavior is generic and too weak for confident execution.",
            )
        )

    current_vague = _is_vague_current(task.current_behavior)
    if current_vague:
        warnings.append(
            SemanticWarning(
                warning_type="vague_current_behavior",
                severity=MissingSeverity.IMPORTANT,
                message="Current behavior is vague; provide concrete symptoms or failure details.",
            )
        )
        missing.append(
            MissingInformation(
                field="current_behavior_detail",
                severity=MissingSeverity.IMPORTANT,
                message="Current behavior lacks specific failure details.",
                why_it_matters="The agent needs concrete symptoms to localize root cause and avoid over-broad fixes.",
            )
        )

    if task.task_type == TaskType.BUGFIX:
        _evaluate_bugfix(raw_text, task, missing, warnings, expected_generic)
    elif task.task_type == TaskType.REFACTOR:
        _evaluate_refactor(raw_text, task, missing)
    elif task.task_type == TaskType.TEST_GENERATION:
        _evaluate_test_generation(raw_text, task, missing)

    status = _assign_status(missing)
    package_type = _status_to_package_type(status)
    recommended_action = _recommended_action(status, missing)

    return SufficiencyResult(
        status=status,
        package_type=package_type,
        missing_information=missing,
        semantic_warnings=warnings,
        recommended_action=recommended_action,
    )


def _evaluate_bugfix(
    raw_text: str,
    task: IntermediateTask,
    missing: List[MissingInformation],
    warnings: List[SemanticWarning],
    expected_generic: bool,
) -> None:
    if not _has_text(task.current_behavior):
        missing.append(
            MissingInformation(
                field="current_behavior",
                severity=MissingSeverity.BLOCKING,
                message="Current behavior is missing.",
                why_it_matters="A bugfix requires a concrete failure description to validate the fix.",
            )
        )

    if not _has_text(task.expected_behavior) or expected_generic:
        missing.append(
            MissingInformation(
                field="expected_behavior",
                severity=MissingSeverity.BLOCKING,
                message="Expected behavior is missing or too generic.",
                why_it_matters="Without specific expected behavior, a fix can accidentally preserve the bug or introduce regressions.",
            )
        )

    if not _has_evidence_or_target(raw_text, task):
        missing.append(
            MissingInformation(
                field="evidence_or_target_area",
                severity=MissingSeverity.BLOCKING,
                message="No error evidence or target area was provided.",
                why_it_matters="At least one concrete signal is required to narrow investigation and avoid blind edits.",
            )
        )

    if expected_generic:
        warnings.append(
            SemanticWarning(
                warning_type="weak_bugfix_goal",
                severity=MissingSeverity.IMPORTANT,
                message="Bugfix expected state should describe user-visible behavior, not only that the bug is fixed.",
            )
        )


def _evaluate_refactor(raw_text: str, task: IntermediateTask, missing: List[MissingInformation]) -> None:
    if not _has_refactor_goal(task):
        missing.append(
            MissingInformation(
                field="refactor_goal",
                severity=MissingSeverity.BLOCKING,
                message="Refactor goal is missing.",
                why_it_matters="Refactors need a clear objective so changes stay purposeful and measurable.",
            )
        )

    if not _has_target_area(raw_text, task):
        missing.append(
            MissingInformation(
                field="target_area",
                severity=MissingSeverity.BLOCKING,
                message="Target file/function/component is missing.",
                why_it_matters="A target area limits blast radius and prevents broad speculative cleanup.",
            )
        )

    if not _has_invariants(raw_text, task):
        missing.append(
            MissingInformation(
                field="invariants",
                severity=MissingSeverity.BLOCKING,
                message="Invariants or preserved behavior were not specified.",
                why_it_matters="Refactors without invariants are risky because behavior regressions are hard to detect.",
            )
        )


def _evaluate_test_generation(raw_text: str, task: IntermediateTask, missing: List[MissingInformation]) -> None:
    if not _has_behavior_to_test(task):
        missing.append(
            MissingInformation(
                field="behavior_to_test",
                severity=MissingSeverity.BLOCKING,
                message="Behavior to test is missing.",
                why_it_matters="Tests need a defined behavior so assertions are meaningful.",
            )
        )

    if not _has_target_area(raw_text, task):
        missing.append(
            MissingInformation(
                field="test_target",
                severity=MissingSeverity.BLOCKING,
                message="Target file/function/component is missing.",
                why_it_matters="Without a target, generated tests may not map to the intended code path.",
            )
        )

    if not _has_expected_cases(task):
        missing.append(
            MissingInformation(
                field="expected_cases",
                severity=MissingSeverity.IMPORTANT,
                message="Expected test cases are underspecified.",
                why_it_matters="Case coverage defines what correctness and edge handling the tests must enforce.",
            )
        )


def _assign_status(missing_information: List[MissingInformation]) -> PackageStatus:
    blocking = sum(1 for item in missing_information if item.severity == MissingSeverity.BLOCKING)
    important = sum(1 for item in missing_information if item.severity == MissingSeverity.IMPORTANT)

    if blocking >= 2:
        return PackageStatus.INSUFFICIENT
    if blocking == 1:
        return PackageStatus.USABLE_WITH_CAUTION
    if important >= 2:
        return PackageStatus.USABLE_WITH_CAUTION
    return PackageStatus.READY


def _status_to_package_type(status: PackageStatus) -> PackageType:
    if status == PackageStatus.INSUFFICIENT:
        return PackageType.EXPLORATION
    return PackageType.EXECUTION


def _recommended_action(status: PackageStatus, missing: List[MissingInformation]) -> str:
    if status == PackageStatus.READY:
        return "Proceed with execution package. Apply minimal changes and validate with tests."
    if status == PackageStatus.USABLE_WITH_CAUTION:
        return "Proceed with execution package, but confirm uncertain requirements before finalizing changes."
    fields = ", ".join(item.field for item in missing[:4]) if missing else "critical requirements"
    return f"Use exploration package first to gather missing details ({fields}) before making a confident fix."


def _has_text(value: str | None) -> bool:
    return bool(value and value.strip())


def _norm(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"\s+", " ", value)
    return value.strip(" .")


def _is_generic_expected(expected: str | None) -> bool:
    if not _has_text(expected):
        return False
    return _norm(expected) in GENERIC_EXPECTED_BEHAVIOR


def _is_vague_current(current: str | None) -> bool:
    if not _has_text(current):
        return False
    return _norm(current) in VAGUE_CURRENT_BEHAVIOR


def _has_error_message(raw_text: str, task: IntermediateTask) -> bool:
    haystack = f"{raw_text}\n{task.current_behavior or ''}".lower()
    return bool(re.search(r"\b(typeerror|valueerror|referenceerror|syntaxerror|error|exception|failed|failure|crash)\b", haystack))


def _has_stack_trace(raw_text: str) -> bool:
    lowered = raw_text.lower()
    return "traceback" in lowered or "stack trace" in lowered


def _has_failing_test(raw_text: str) -> bool:
    lowered = raw_text.lower()
    return bool(re.search(r"failing test|test fails|assertionerror|expected .* got .*|pytest|jest", lowered))


def _has_reproduction(task: IntermediateTask, raw_text: str) -> bool:
    if task.reproduction_steps:
        return True
    lowered = raw_text.lower()
    return "reproduction" in lowered or "steps to reproduce" in lowered or "repro" in lowered


def _has_observed_mismatch(raw_text: str, task: IntermediateTask) -> bool:
    lowered = raw_text.lower()
    if re.search(r"expected .* got .*", lowered):
        return True
    if "even though" in lowered:
        return True
    return _has_text(task.current_behavior) and _has_text(task.expected_behavior)


def _area_looks_like_file_or_symbol(area: str) -> bool:
    return bool(FILE_PATH_RE.search(area) or CODE_SYMBOL_RE.search(area))


def _has_target_area(raw_text: str, task: IntermediateTask) -> bool:
    if any(_area_looks_like_file_or_symbol(area) for area in task.likely_areas):
        return True
    if FILE_PATH_RE.search(raw_text):
        return True
    return bool(re.search(r"\b(component|function|method|class)\b", raw_text, re.I))


def _has_evidence_or_target(raw_text: str, task: IntermediateTask) -> bool:
    return any(
        [
            _has_error_message(raw_text, task),
            _has_stack_trace(raw_text),
            _has_failing_test(raw_text),
            _has_reproduction(task, raw_text),
            _has_observed_mismatch(raw_text, task),
            _has_target_area(raw_text, task),
        ]
    )


def _has_refactor_goal(task: IntermediateTask) -> bool:
    if not _has_text(task.goal):
        return False
    goal = _norm(task.goal)
    if "requested code task" in goal:
        return False
    return "refactor" in goal or "cleanup" in goal or "restructure" in goal or "simplify" in goal


def _has_invariants(raw_text: str, task: IntermediateTask) -> bool:
    text = " ".join([raw_text] + task.constraints + task.non_goals).lower()
    markers = [
        "preserve",
        "unchanged",
        "invariant",
        "behavior remains",
        "public api",
        "do not change behavior",
    ]
    return any(marker in text for marker in markers)


def _has_behavior_to_test(task: IntermediateTask) -> bool:
    if _has_text(task.expected_behavior) or _has_text(task.current_behavior):
        return True
    return _has_text(task.goal) and "test" not in _norm(task.goal)


def _has_expected_cases(task: IntermediateTask) -> bool:
    case_sources = " ".join(task.acceptance_criteria + task.edge_cases).lower()
    if any(marker in case_sources for marker in ["edge", "case", "monthly", "annual", "null", "empty", "invalid"]):
        return True
    # Multiple acceptance criteria usually implies at least baseline + variant cases.
    return len(task.acceptance_criteria) >= 2
