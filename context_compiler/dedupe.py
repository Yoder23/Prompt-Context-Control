from __future__ import annotations

import re
from typing import Iterable

from .models import IntermediateTask


def is_compiled_narrative_overlap(text: str, task: IntermediateTask) -> bool:
    lowered = text.lower()
    has_evidence = bool(
        re.search(r"(?:[\w.-]+/)+[\w.-]+\.[A-Za-z0-9]+", text)
        or re.search(r"\b(typeerror|valueerror|referenceerror|assertionerror|traceback|stack trace|expected .* got .*|repro|steps?)\b", lowered)
        or re.search(r"\b(function|component|class|def |export |const )\b", text)
    )
    if has_evidence:
        return False

    segment_words = _words(text)
    compiled_words = _words(
        " ".join(
            [
                task.goal or "",
                task.current_behavior or "",
                task.expected_behavior or "",
                " ".join(task.constraints),
                " ".join(task.non_goals),
                " ".join(task.acceptance_criteria),
            ]
        )
    )
    if not segment_words or not compiled_words:
        return False
    overlap = len(segment_words & compiled_words) / max(1, len(segment_words))
    return overlap >= 0.45


def _words(text: str) -> set[str]:
    stop = {
        "the", "and", "for", "that", "this", "with", "from", "have", "has", "are", "was", "were",
        "you", "can", "please", "help", "maybe", "think", "issue", "problem", "task", "coding",
    }
    return {w for w in re.findall(r"[a-z][a-z0-9_]{2,}", text.lower()) if w not in stop}


def dedupe_requirements(items: Iterable[str]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for item in items:
        key = re.sub(r"[^a-z0-9]+", " ", item.lower()).strip()
        if key and key not in seen:
            output.append(item.strip())
            seen.add(key)
    return output


def prune_compiled_narrative(text: str, task: IntermediateTask) -> str:
    pieces = re.split(r"(?<=[.!?])\s+", text.strip())
    kept: list[str] = []
    for piece in pieces:
        p = piece.strip()
        if not p:
            continue
        has_evidence = bool(
            re.search(r"(?:[\w.-]+/)+[\w.-]+\.[A-Za-z0-9]+", p)
            or re.search(r"\b(typeerror|valueerror|referenceerror|assertionerror|traceback|stack trace|expected .* got .*|repro|steps?)\b", p.lower())
            or re.search(r"\b(function|component|class|def |export |const )\b", p)
        )
        if has_evidence:
            kept.append(p)
            continue
        if is_compiled_narrative_overlap(p, task):
            continue
        kept.append(p)
    return " ".join(kept).strip()
