from __future__ import annotations

import re

from .dedupe import dedupe_requirements
from .models import RequirementPreservation


def check_preservation(raw_text: str, compiled_prompt: str) -> RequirementPreservation:
    explicit = _extract_explicit_requirements(raw_text)
    compiled = _extract_explicit_requirements(compiled_prompt)

    preserved = [x for x in explicit if _contains(compiled_prompt, x)]
    lost = [x for x in explicit if x not in preserved]
    hallucinated = [x for x in compiled if x not in explicit and not _contains(raw_text, x)]
    weakened = [x for x in preserved if _is_weakened(raw_text, compiled_prompt, x)]

    total = max(1, len(explicit))
    score = 1.0
    score -= min(0.8, len(lost) * 0.2)
    score -= min(0.4, len(hallucinated) * 0.1)
    score -= min(0.3, len(weakened) * 0.08)

    return RequirementPreservation(
        preserved_requirements=preserved,
        lost_requirements=lost,
        hallucinated_requirements=hallucinated,
        weakened_requirements=weakened,
        preservation_score=round(max(0.0, min(1.0, score)), 2),
    )


def _extract_explicit_requirements(text: str) -> list[str]:
    out: list[str] = []
    skip_headers = {
        "acceptance criteria:",
        "constraints:",
        "non-goals:",
        "avoid:",
        "output:",
        "relevant context:",
        "summarized context:",
    }
    for line in text.splitlines():
        s = line.strip(" -\t")
        if not s:
            continue
        if s.lower() in skip_headers:
            continue
        if re.search(r"^failing test:\s*", s, re.I):
            continue
        if re.search(r"^error:\s*", s, re.I):
            continue
        if re.search(r"\b(must|should|need to|expected|preserve|do not|don't|avoid|update tests|add tests|keep unchanged|no refactor|minimal change|constraint|non-goal)\b", s, re.I):
            out.append(_normalize(s))
        elif re.search(r"\b(add|update|run|include)\b[^.\n]{0,50}\btests?\b", s, re.I):
            out.append(_normalize(s))
    for m in re.findall(
        r"\b((?:must|should|need to|expected|preserve|do not|don't|avoid|keep unchanged|no refactor|minimal change)[^.\n]{5,220}|(?:add|update|run)[^.\n]{0,60}tests?[^.\n]{0,140})",
        text,
        re.I,
    ):
        out.append(_normalize(m))
    filtered: list[str] = []
    for item in dedupe_requirements(out):
        if re.search(r"\bexpected\b.*\bgot\b", item, re.I):
            continue
        filtered.append(item)
    return filtered


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip(" .")).lower()


def _contains(text: str, requirement: str) -> bool:
    req = requirement.lower()
    hay = text.lower()
    if req in hay:
        return True
    words = [w for w in re.findall(r"[a-z0-9]+", req) if len(w) > 3]
    if not words:
        return False
    hits = sum(1 for w in words if w in hay)
    return hits / max(1, len(words)) >= 0.65


def _is_weakened(source: str, compiled: str, req: str) -> bool:
    src = source.lower()
    comp = compiled.lower()
    if "do not" in req and "do not" not in comp and "avoid" not in comp:
        return True
    if "expected" in req and "expected" not in comp and "should" not in comp:
        return True
    return False
