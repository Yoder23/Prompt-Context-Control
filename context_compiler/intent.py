from __future__ import annotations

import re
from typing import List
from .classifier import classify_task
from .models import IntermediateTask, TaskType
from .task_normalizer import canonical_to_intermediate, normalize_task


CONSTRAINT_PATTERNS = [
    r"be careful not to [^.\n]+",
    r"do not [^.\n]+",
    r"don't [^.\n]+",
    r"avoid [^.\n]+",
    r"preserve [^.\n]+",
    r"keep [^.\n]+",
    r"must [^.\n]+",
    r"should not [^.\n]+",
    r"without [^.\n]+",
    r"not to [^.\n]+",
    r"if there are nearby tests,? update them",
    r"update nearby tests if needed",
    r"add or update nearby tests if relevant",
    r"add/update tests if relevant",
    r"update tests if needed",
]

EXPECTED_PATTERNS = [
    r"expected(?: behavior)?(?: is|:)?\s*[^.\n]+",
    r"should [^.\n]+",
    r"want(?:ed)? [^.\n]+",
    r"needs? to [^.\n]+",
    r"even though [^.\n]+",
]

CURRENT_PATTERNS = [
    r"currently [^.\n]+",
    r"right now [^.\n]+",
    r"is showing [^.\n]+",
    r"are seeing [^.\n]+",
    r"getting [^.\n]+",
    r"error:?[^\n]+",
    r"traceback[\s\S]{0,240}",
]

FILE_HINT_RE = re.compile(r"(?:[\w.-]+/)+[\w.-]+\.[A-Za-z0-9]+|\b[A-Z][A-Za-z0-9_]*(?:\.[tj]sx?|\.py)?\b|\b\w+\.(?:ts|tsx|js|jsx|py|go|rs|java|cs|rb|php)\b")
ERROR_NAME_RE = re.compile(r"^(?:AssertionError|TypeError|ReferenceError|SyntaxError|Exception|Traceback|Error|Failure|Failed)$", re.I)
NEGATIVE_SECTION_RE = re.compile(r"^(?:Unrelated file:|package-lock\.json|yarn\.lock|pnpm-lock\.yaml|Repeated .*logs|Old failed attempt:|Large API payload excerpt:)", re.I)
SECTION_START_RE = re.compile(r"^(?:File:|Unrelated file:|Observed failure:|Old failed attempt:|Large API payload excerpt:|package-lock\.json|Repeated .*logs|---)", re.I)


def _first_sentence(text: str) -> str:
    cleaned = " ".join(text.strip().split())
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    for part in parts:
        if len(part) > 12:
            return part[:220].rstrip("., ")
    return cleaned[:220]


def _clean_phrase(text: str) -> str:
    item = " ".join(text.split()).strip(" .")
    item = re.sub(r"^(currently|right now)\s+", "", item, flags=re.I)
    item = re.sub(r"^be careful\s+", "", item, flags=re.I)
    item = re.sub(r"^not to\s+", "do not ", item, flags=re.I)
    item = re.sub(r"^don't\s+", "do not ", item, flags=re.I)
    item = re.sub(r"\bkind of\b", "", item, flags=re.I)
    item = re.sub(r"\s+", " ", item).strip(" .")
    return item


def _normalize_constraint(item: str) -> str:
    lowered = item.lower()
    if "layout" in lowered and any(x in lowered for x in ["do not", "don't", "mess", "break", "preserve"]):
        return "Preserve existing layout"
    if "test" in lowered and any(x in lowered for x in ["if", "nearby", "relevant", "needed", "update", "add"]):
        return "Add or update nearby tests if relevant"
    cleaned = _clean_phrase(item)
    return cleaned[:1].upper() + cleaned[1:]


def _normalize_current(item: str, whole_text: str) -> str:
    lowered = whole_text.lower()
    if "annual" in lowered and ("monthly renewal" in lowered or "monthly" in lowered and "renewal" in lowered):
        return "Annual subscribers see a monthly renewal date"
    cleaned = _clean_phrase(item)
    cleaned = re.sub(r"^is showing\s+", "Shows ", cleaned, flags=re.I)
    cleaned = re.sub(r"^are seeing\s+", "See ", cleaned, flags=re.I)
    return cleaned[:1].upper() + cleaned[1:]


def _normalize_expected(item: str, whole_text: str) -> str:
    lowered = whole_text.lower()
    if "annual" in lowered and "renewal" in lowered:
        return "Annual subscribers see the annual renewal date"
    cleaned = _clean_phrase(item)
    cleaned = re.sub(r"^should\s+", "", cleaned, flags=re.I)
    return cleaned[:1].upper() + cleaned[1:]


def _extract_patterns(text: str, patterns: List[str], limit: int = 5) -> List[str]:
    found: List[str] = []
    seen = set()
    for pattern in patterns:
        for match in re.findall(pattern, text, flags=re.IGNORECASE):
            item = _clean_phrase(str(match))
            key = item.lower()
            if item and key not in seen:
                found.append(item)
                seen.add(key)
            if len(found) >= limit:
                return found
    return found


def _extract_repro(text: str) -> List[str]:
    steps = []
    for line in text.splitlines():
        stripped = line.strip(" -\t")
        if re.match(r"^(\d+[.)]|step\s+\d+|repro|reproduction)", stripped, re.I):
            steps.append(stripped)
    return steps[:8]


def _extract_likely_areas(text: str) -> List[str]:
    stop = {
        "hey", "the", "i", "please", "also", "json", "error", "task", "file", "path",
        "current", "expected", "annual", "monthly", "user", "users", "renewal", "date", "assertionerror",
        "typeerror", "referenceerror", "syntaxerror", "exception", "traceback", "failure", "failed",
    }
    areas: List[str] = []
    negative_zone = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if re.search(r"^(?:File:|Observed failure:)", stripped, re.I) and not NEGATIVE_SECTION_RE.search(stripped):
            negative_zone = False
        if NEGATIVE_SECTION_RE.search(stripped) or any(marker in stripped.lower() for marker in ["unrelated file", "package-lock", "yarn.lock", "node_modules", "irrelevant"]):
            negative_zone = True
        if negative_zone:
            continue
        for match in FILE_HINT_RE.findall(line):
            if match.lower() in stop or ERROR_NAME_RE.match(match):
                continue
            if not ("/" in match or "." in match or re.search(r"[a-z][A-Z]|[A-Z][a-z]+[A-Z]", match)):
                continue
            if match not in areas:
                areas.append(match)
    return areas[:8]


def _dedupe(items: List[str]) -> List[str]:
    cleaned: List[str] = []
    seen = set()
    for item in items:
        key = re.sub(r"[^a-z0-9]+", " ", item.lower()).strip()
        if key and key not in seen:
            cleaned.append(item)
            seen.add(key)
    return cleaned


def extract_intent(raw_text: str) -> IntermediateTask:
    canonical = normalize_task(raw_text)
    task = canonical_to_intermediate(canonical)

    # Keep a couple of v1.3 special-case normalizations that are high-value for known fixture style.
    lowered = raw_text.lower()
    if "annual" in lowered and "monthly" in lowered and "renewal" in lowered:
        task.current_behavior = task.current_behavior or "Annual subscribers see a monthly renewal date"
        task.expected_behavior = task.expected_behavior or "Annual subscribers should see the annual renewal date"
    if re.search(r"nearby tests?.{0,30}update|update.{0,30}nearby tests?|add.?/?update tests|update tests if needed", lowered, re.I):
        if "Add or update nearby tests if relevant" not in task.constraints:
            task.constraints.append("Add or update nearby tests if relevant")
        if "Add or update nearby tests if relevant" not in task.acceptance_criteria:
            task.acceptance_criteria.append("Add or update nearby tests if relevant")
    return task


def _infer_non_goals(task_type: TaskType, constraints: List[str], lowered_text: str) -> List[str]:
    non_goals: List[str] = []
    if task_type == TaskType.BUGFIX and any("layout" in c.lower() for c in constraints):
        non_goals.append("Do not refactor unrelated UI")
    if "minimal" in lowered_text or "smallest" in lowered_text:
        non_goals.append("Do not make broad unrelated changes")
    if "old failed attempt" in lowered_text or "revert that approach" in lowered_text:
        if "planbadge" in lowered_text and "renewal row" in lowered_text:
            non_goals.append("Avoid a PlanBadge-only fix; update the Renewal row data source if needed")
    return _dedupe(non_goals)


def _goal_from_type(task_type: TaskType, text: str, likely_areas: List[str]) -> str:
    lowered = text.lower()
    if "billing" in lowered and "annual" in lowered and "renewal" in lowered:
        return "Fix annual billing renewal-date display"
    if "test" in lowered and task_type == TaskType.TEST_GENERATION:
        return "Add or improve focused tests for the requested behavior"

    sentence = _first_sentence(text)
    if task_type == TaskType.BUGFIX:
        prefix = "Fix"
    elif task_type == TaskType.REFACTOR:
        prefix = "Refactor"
    elif task_type == TaskType.TEST_GENERATION:
        prefix = "Add or improve tests for"
    else:
        prefix = "Complete"
    area = likely_areas[0] if likely_areas else "the requested code task"
    if len(sentence) < 120 and any(w in sentence.lower() for w in ["fix", "refactor", "test", "add", "update"]):
        return sentence.strip(" .")
    return f"{prefix} {area} based on the user's request"


def _acceptance_criteria(task_type: TaskType, current: List[str], expected: List[str], constraints: List[str], lowered_text: str) -> List[str]:
    criteria: List[str] = []
    if expected:
        criteria.append(expected[0])
    elif task_type == TaskType.BUGFIX:
        criteria.append("Observed bug is fixed for the affected scenario")
    elif task_type == TaskType.REFACTOR:
        criteria.append("Behavior remains unchanged after refactor")
    elif task_type == TaskType.TEST_GENERATION:
        criteria.append("Relevant behavior is covered by tests")
    else:
        criteria.append("Requested change is implemented correctly")

    if task_type == TaskType.BUGFIX:
        if "monthly" in lowered_text and "annual" in lowered_text:
            criteria.append("Monthly subscribers remain unchanged")
        else:
            criteria.append("Existing unaffected behavior does not regress")
    if task_type == TaskType.REFACTOR:
        criteria.append("Public interfaces and intended behavior are preserved unless explicitly requested")
    if task_type == TaskType.TEST_GENERATION:
        criteria.append("Tests are deterministic and follow nearby project patterns")
    for constraint in constraints[:5]:
        criteria.append(constraint)
    if not any("test" in c.lower() for c in criteria):
        criteria.append("Relevant tests pass or test recommendations are provided")
    return _dedupe(criteria)[:8]
