from __future__ import annotations

import re
from .models import TaskType


BUG_WORDS = {
    "bug", "fix", "broken", "error", "exception", "traceback", "stack trace",
    "failing", "failure", "incorrect", "wrong", "regression", "issue", "crash"
}
DEBUG_WORDS = {
    "debug", "debugging", "investigate", "diagnose", "why is", "trace", "repro", "reproduce"
}
REVIEW_WORDS = {
    "review", "code review", "audit", "inspect", "look for issues", "find issues"
}
FEATURE_WORDS = {
    "feature", "implement", "add support", "add endpoint", "build", "new capability"
}
DOC_WORDS = {
    "docs", "documentation", "readme", "comment", "docstring", "usage guide"
}
MIGRATION_WORDS = {
    "migrate", "migration", "upgrade", "move from", "port", "deprecate"
}
PERFORMANCE_WORDS = {
    "performance", "optimize", "latency", "slow", "throughput", "memory leak", "cpu"
}
SECURITY_WORDS = {
    "security", "vulnerability", "xss", "sql injection", "csrf", "auth", "encryption", "sanitize"
}
REFACTOR_WORDS = {
    "refactor", "cleanup", "clean up", "simplify", "restructure", "decompose",
    "rename", "extract", "architecture", "technical debt", "maintainability"
}
TEST_WORDS = {
    "test", "tests", "unit test", "integration test", "coverage", "jest", "pytest",
    "spec", "assert", "mock", "test case"
}


def _score(text: str, words: set[str]) -> int:
    lowered = text.lower()
    total = 0
    for word in words:
        if " " in word:
            total += 2 * len(re.findall(re.escape(word), lowered))
        else:
            total += len(re.findall(rf"\b{re.escape(word)}\b", lowered))
    return total


def classify_task(text: str) -> TaskType:
    scores = {
        TaskType.BUGFIX: _score(text, BUG_WORDS),
        TaskType.REFACTOR: _score(text, REFACTOR_WORDS),
        TaskType.TEST_GENERATION: _score(text, TEST_WORDS),
        TaskType.DEBUGGING: _score(text, DEBUG_WORDS),
        TaskType.CODE_REVIEW: _score(text, REVIEW_WORDS),
        TaskType.FEATURE: _score(text, FEATURE_WORDS),
        TaskType.DOCUMENTATION: _score(text, DOC_WORDS),
        TaskType.MIGRATION: _score(text, MIGRATION_WORDS),
        TaskType.PERFORMANCE: _score(text, PERFORMANCE_WORDS),
        TaskType.SECURITY: _score(text, SECURITY_WORDS),
    }
    # If the user asks to add tests while fixing a bug, bugfix should win.
    if scores[TaskType.BUGFIX] > 0 and scores[TaskType.TEST_GENERATION] <= scores[TaskType.BUGFIX] + 2:
        return TaskType.BUGFIX
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else TaskType.GENERAL_CODING
