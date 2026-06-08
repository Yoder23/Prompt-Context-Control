from __future__ import annotations

from typing import List

from .models import OptimizationMode, TaskType


def generate_output_policy(task_type: TaskType, mode: OptimizationMode | str) -> dict:
    m = OptimizationMode(mode)

    policy_map = {
        TaskType.BUGFIX: [
            "Root cause",
            "Files changed",
            "Patch summary",
            "Tests run/recommended",
            "No long background",
            "No unrelated refactors",
        ],
        TaskType.REFACTOR: [
            "Brief plan",
            "Changed files",
            "Behavior preserved",
            "Tests",
            "No broad rewrites unless necessary",
        ],
        TaskType.DEBUGGING: [
            "Findings",
            "Likely root cause",
            "Missing info",
            "Next action",
            "Do not patch unless evidence is sufficient",
        ],
        TaskType.CODE_REVIEW: [
            "Only high-confidence issues",
            "Group by severity",
            "Include file/line when available",
            "Avoid style nitpicks unless requested",
        ],
        TaskType.TEST_GENERATION: [
            "Test cases added",
            "Files changed",
            "How to run tests",
            "No long explanation",
        ],
    }

    generic = [
        "Brief implementation summary",
        "Files changed",
        "Validation steps",
        "Keep response concise",
    ]

    selected: List[str] = list(policy_map.get(task_type, generic))

    if m in {OptimizationMode.AGGRESSIVE, OptimizationMode.MAX_SAVINGS}:
        selected = selected[:4]
    if m == OptimizationMode.MAX_SAVINGS:
        selected = [x for x in selected if "long" not in x.lower()][:3] + ["Use terse bullets only"]

    return {
        "verbosity": "concise" if m != OptimizationMode.SAFE else "balanced",
        "format": selected,
        "do_not_include": [
            "Long background explanations",
            "Unrelated refactors",
            "Full file rewrites unless necessary",
        ][: 2 if m == OptimizationMode.MAX_SAVINGS else 3],
    }
