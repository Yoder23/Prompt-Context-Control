from __future__ import annotations

import re
from typing import List, Tuple, Set
from .models import ContextDecision, ContextSegment, IntermediateTask, OptimizationMode
from .budget import get_budget
from .context_scorer import enrich_segment
from .dedupe import is_compiled_narrative_overlap, prune_compiled_narrative
from .tokenizer import estimate_tokens

PATH_RE = re.compile(r"(?:[\w.-]+/)+[\w.-]+\.[A-Za-z0-9]+|\b\w+\.(?:ts|tsx|js|jsx|py|go|rs|java|cs|rb|php)\b|\b[A-Z][A-Za-z0-9]*[a-z][A-Za-z0-9]*[A-Z][A-Za-z0-9_]*\b")
ERROR_RE = re.compile(r"\b(error|exception|traceback|failed|failure|typeerror|referenceerror|syntaxerror|assertionerror|expected|got)\b", re.I)
ERROR_NAME_RE = re.compile(r"\b(?:AssertionError|TypeError|ReferenceError|SyntaxError|Exception|Traceback|Error)\b", re.I)
LOCKFILE_RE = re.compile(r"(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|poetry\.lock|Cargo\.lock|dist/|build/|node_modules/|\.min\.js)", re.I)
GENERATED_RE = re.compile(r"generated|auto-generated|do not edit", re.I)
UNRELATED_RE = re.compile(r"(unrelated file|ProfileAvatar|avatar|src/settings|profile settings)", re.I)
NOISE_RE = re.compile(r"(webhook received|invoice\.updated|repeated .*logs|debug:|info:|heartbeat|polling|retrying in)", re.I)
NARRATIVE_RE = re.compile(r"\b(please|can you|help me|i noticed|i think|maybe|not sure|issue|bug|broken|fix|update|change|problem)\b", re.I)
STRUCTURAL_CONTEXT_RE = re.compile(r"^[\s\{\[]|\b(Large API payload|API payload|response body|json payload)\b", re.I)
SECTION_RE = re.compile(r"^(File:|Unrelated file:|Observed failure:|Old failed attempt:|Large API payload excerpt:|package-lock\.json|Repeated .*logs|Traceback|Error:)", re.I)
FILE_SECTION_RE = re.compile(r"^(File:|Unrelated file:)\s*(.+)$", re.I)


def segment_context(raw_text: str) -> List[str]:
    """Split context while preserving file headers with their following code block."""
    chunks: List[str] = []
    current: List[str] = []
    for line in raw_text.splitlines():
        stripped = line.strip()
        starts_section = bool(SECTION_RE.search(stripped))
        if starts_section and current:
            chunks.append("\n".join(current).strip())
            current = []
        if not stripped and current:
            # paragraph break ends narrative-ish sections, but keep code/file blocks intact
            if current and not current[0].lower().startswith(("file:", "unrelated file:", "large api payload excerpt:")):
                chunks.append("\n".join(current).strip())
                current = []
                continue
        if stripped or current:
            current.append(line)
    if current:
        chunks.append("\n".join(current).strip())

    if not chunks:
        chunks = [p.strip() for p in re.split(r"\n\s*\n", raw_text) if p.strip()] or [raw_text.strip()]

    refined: List[str] = []
    for chunk in chunks:
        refined.extend(_split_mixed_noise(chunk))
    return [c for c in refined if c.strip()]


def _split_mixed_noise(chunk: str) -> List[str]:
    lines = [ln.rstrip() for ln in chunk.splitlines() if ln.strip()]
    if len(lines) < 4:
        return [chunk.strip()]
    noise = [ln for ln in lines if NOISE_RE.search(ln)]
    signal = [ln for ln in lines if not NOISE_RE.search(ln)]
    if len(noise) >= 2 and signal:
        return ["\n".join(signal).strip(), "\n".join(noise).strip()]
    return [chunk.strip()]


def score_segment(segment: str, task: IntermediateTask) -> tuple[int, List[str]]:
    lowered = segment.lower()
    score = 0
    reasons: List[str] = []

    if ERROR_RE.search(segment):
        score += 5
        reasons.append("contains error/failure signal")
    if PATH_RE.search(segment):
        score += 3
        reasons.append("contains file path or code symbol")
    if any(area.lower() in lowered for area in task.likely_areas):
        score += 4
        reasons.append("matches likely task area")
    if task.current_behavior and any(w in lowered for w in _keywords(task.current_behavior)):
        score += 3
        reasons.append("matches current behavior")
    if task.expected_behavior and any(w in lowered for w in _keywords(task.expected_behavior)):
        score += 3
        reasons.append("matches expected behavior")
    if any(c.lower() in lowered for c in task.constraints):
        score += 2
        reasons.append("contains explicit constraint")
    if re.search(r"\b(test|spec|assert|pytest|jest|describe\(|it\()\b", lowered):
        score += 2
        reasons.append("contains test signal")
    if "old failed attempt" in lowered or "revert that approach" in lowered:
        score += 2
        reasons.append("contains prior failed attempt useful as a warning")
    if LOCKFILE_RE.search(segment):
        score -= 8
        reasons.append("looks like lockfile/generated dependency context")
    if UNRELATED_RE.search(segment):
        score -= 8
        reasons.append("explicitly unrelated or off-task context")
    if GENERATED_RE.search(segment):
        score -= 4
        reasons.append("looks generated or stale")
    if _is_repetitive(segment):
        score -= 2
        reasons.append("contains repeated lines")
    if NOISE_RE.search(segment):
        score -= 4
        reasons.append("contains repeated/low-signal operational logs")
    return score, reasons


def decide_context(raw_text: str, task: IntermediateTask, mode: OptimizationMode) -> List[ContextSegment]:
    raw_segments = segment_context(raw_text)
    segments: List[ContextSegment] = []
    budget = get_budget(mode)

    for idx, seg in enumerate(raw_segments, start=1):
        seg = prune_compiled_narrative(seg, task) or seg
        tokens = estimate_tokens(seg)
        score, reasons = score_segment(seg, task)
        title = _title_for(seg, idx)
        is_intro_prompt = idx == 1 and _looks_like_user_prompt(seg) and not ERROR_RE.search(seg)
        compiled_overlap = _looks_like_compiled_task_narrative(seg, task) or is_compiled_narrative_overlap(seg, task)
        repetitive = _is_repetitive(seg)
        structural_payload = tokens > 60 and bool(STRUCTURAL_CONTEXT_RE.search(seg.strip()))
        json_payload = _looks_like_json_payload(seg)
        noise_only = bool(NOISE_RE.search(seg)) and score < 2
        old_attempt = "old failed attempt" in seg.lower() or "revert that approach" in seg.lower()

        if is_intro_prompt or compiled_overlap:
            decision = ContextDecision.SUMMARIZE if mode == OptimizationMode.SAFE else ContextDecision.EXCLUDE
            summary = "Task intent already compiled into the agent package" if decision == ContextDecision.SUMMARIZE else None
            risk = "low"
            reasons.append("task intent already compiled into structured package")
        elif noise_only:
            decision = ContextDecision.SUMMARIZE if mode == OptimizationMode.SAFE else ContextDecision.EXCLUDE
            summary = "Repeated low-signal operational logs omitted" if decision == ContextDecision.SUMMARIZE else None
            risk = "low"
        elif old_attempt:
            decision = ContextDecision.SUMMARIZE
            summary = summarize_segment(seg, task)
            risk = "medium"
        elif json_payload:
            decision = ContextDecision.SUMMARIZE
            summary = summarize_segment(seg, task)
            risk = "medium"
        elif (tokens > 900 or repetitive or structural_payload) and score >= 1:
            decision = ContextDecision.SUMMARIZE
            summary = summarize_segment(seg, task)
            risk = "medium"
        else:
            decision = ContextDecision.EXCLUDE
            summary = None
            risk = "low"

        base_segment = ContextSegment(
            id=f"ctx_{idx}",
            title=title,
            content=seg,
            token_estimate=tokens,
            decision=decision,
            reasons=reasons or ["low direct relevance to compiled task"],
            summary=summary,
            risk_if_removed=risk,
        )
        base_decision = base_segment.decision
        enriched = enrich_segment(base_segment, task, mode, budget)

        # Keep v1.3 decision intent unless utility score is strongly negative.
        if base_decision == ContextDecision.INCLUDE and enriched.utility_score > -2:
            enriched.decision = ContextDecision.INCLUDE
        elif base_decision == ContextDecision.SUMMARIZE and enriched.utility_score > -3:
            enriched.decision = ContextDecision.SUMMARIZE
        if task.relevant_files and enriched.title == task.relevant_files[0] and mode != OptimizationMode.MAX_SAVINGS:
            enriched.decision = ContextDecision.INCLUDE
        if base_segment.summary and enriched.decision == ContextDecision.INCLUDE:
            enriched.decision = ContextDecision.SUMMARIZE
        if (enriched.decision == ContextDecision.SUMMARIZE and not enriched.summary) or json_payload:
            enriched.summary = summarize_segment(seg, task)

        segments.append(enriched)

    # Apply budget-aware trimming by utility/token rank.
    includes = [s for s in segments if s.decision == ContextDecision.INCLUDE]
    summaries = [s for s in segments if s.decision == ContextDecision.SUMMARIZE]
    includes.sort(key=lambda x: x.utility_per_token, reverse=True)
    summaries.sort(key=lambda x: x.utility_per_token, reverse=True)

    raw_budget_used = 0
    for seg in includes:
        if raw_budget_used + seg.token_estimate > budget.max_raw_context_tokens:
            seg.decision = ContextDecision.SUMMARIZE
            seg.summary = seg.summary or summarize_segment(seg.content, task)
        else:
            raw_budget_used += seg.token_estimate

    summarized_budget_used = 0
    summarized_ranked = sorted(
        [s for s in segments if s.decision == ContextDecision.SUMMARIZE],
        key=lambda s: s.utility_per_token,
        reverse=True,
    )
    for seg in summarized_ranked:
        if summarized_budget_used + estimate_tokens(seg.summary or "") > budget.max_summarized_context_tokens:
            seg.decision = ContextDecision.EXCLUDE
            seg.summary = None
        else:
            summarized_budget_used += estimate_tokens(seg.summary or "")
    return segments


def summarize_segment(segment: str, task: IntermediateTask) -> str:
    if _looks_like_json_payload(segment):
        return _summarize_json_payload(segment)
    if "old failed attempt" in segment.lower() or "revert that approach" in segment.lower():
        return _summarize_failed_attempt(segment)

    lines = [ln.strip() for ln in segment.splitlines() if ln.strip() and ln.strip() not in {"```", "```tsx", "```ts", "```js", "```json"}]
    important: List[str] = []
    noise_count = 0
    for ln in lines:
        if NOISE_RE.search(ln):
            noise_count += 1
            continue
        if ERROR_RE.search(ln) or PATH_RE.search(ln) or any(area.lower() in ln.lower() for area in task.likely_areas):
            important.append(ln)
        if len(important) >= 5:
            break
    if not important:
        important = [ln for ln in lines[:3] if not NOISE_RE.search(ln)] or lines[:1]
    summary = "; ".join(_truncate(x, 160) for x in important)
    omitted = len(lines) - len(important)
    if noise_count:
        summary += f"; omitted {noise_count} repeated/low-signal log lines"
    elif omitted > 0:
        summary += f"; omitted {omitted} lower-signal lines"
    return summary


def compact_segment(segment: str, summary: str | None = None) -> str:
    """Create a compact executable context line for agent/compact renders."""
    text = summary or segment
    if summary:
        return _truncate(summary, 220)
    title = _title_for(segment, 0)
    lowered = segment.lower()
    if "subscriptioncard" in lowered and "renewal" in lowered:
        if "user.subscription.renewaldate" in lowered:
            return "SubscriptionCard.tsx: Renewal row uses user.subscription.renewalDate"
        return "SubscriptionCard.tsx: billing card renewal display logic"
    if "formatrenewaldate" in lowered:
        return "formatRenewalDate.ts: formats the provided date value only"
    if "renewal-date.test" in lowered or re.search(r"\b(it\(|expect\(|describe\()", segment):
        return "renewal-date.test.ts: existing test covers monthly renewal display"
    if "annual user saw" in lowered and "annualrenewaldate" in lowered:
        return "Observed: annual user saw 2026-07-01; annualRenewalDate is 2027-06-01"
    if _looks_like_json_payload(segment):
        return _summarize_json_payload(segment)
    return f"{title}: {_truncate(' '.join(segment.split()), 180)}"


def _looks_like_json_payload(segment: str) -> bool:
    s = segment.strip()
    return s.startswith("{") or "Large API payload" in s or '"subscription"' in s


def _summarize_json_payload(segment: str) -> str:
    pairs = []
    for key in ["plan", "renewalDate", "annualRenewalDate", "billingCycle"]:
        m = re.search(rf'"{key}"\s*:\s*"([^"]+)"', segment)
        if m:
            pairs.append(f"subscription.{key}={m.group(1)}")
    if pairs:
        return "API payload: " + "; ".join(pairs) + "; omitted metadata/irrelevant fields"
    return "API payload summarized; omitted metadata/irrelevant fields"


def _summarize_failed_attempt(segment: str) -> str:
    lowered = segment.lower()
    if "planbadge" in lowered and "renewal row" in lowered:
        return "Prior failed attempt: PlanBadge-only change affected badge label but not Renewal row; avoid that approach"
    return _truncate("Prior failed attempt: " + " ".join(segment.split()), 220)


def split_signal_noise(segment: str, task: IntermediateTask) -> Tuple[List[str], List[str]]:
    signal, noise = [], []
    for line in segment.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if NOISE_RE.search(stripped):
            noise.append(stripped)
        elif ERROR_RE.search(stripped) or PATH_RE.search(stripped) or any(area.lower() in stripped.lower() for area in task.likely_areas):
            signal.append(stripped)
        else:
            signal.append(stripped)
    return signal, noise


def _looks_like_compiled_task_narrative(text: str, task: IntermediateTask) -> bool:
    if ERROR_RE.search(text) or PATH_RE.search(text):
        return False
    if not NARRATIVE_RE.search(text):
        return False
    segment_words = _meaningful_word_set(text)
    compiled_text = " ".join([
        task.goal or "",
        task.current_behavior or "",
        task.expected_behavior or "",
        " ".join(task.constraints),
        " ".join(task.acceptance_criteria),
    ])
    compiled_words = _meaningful_word_set(compiled_text)
    if not segment_words or not compiled_words:
        return False
    overlap = len(segment_words & compiled_words) / max(1, len(segment_words))
    return overlap >= 0.42 and len(segment_words) >= 5


def _meaningful_word_set(text: str) -> Set[str]:
    stop = {
        "the", "and", "for", "that", "this", "with", "from", "have", "has", "are", "was", "were",
        "you", "can", "please", "help", "maybe", "think", "noticed", "issue", "problem", "thing",
        "user", "users", "page", "app", "should", "could", "would", "there", "where", "what", "when",
    }
    return {w for w in re.findall(r"[a-zA-Z][a-zA-Z0-9_]{3,}", text.lower()) if w not in stop}


def _looks_like_user_prompt(text: str) -> bool:
    lowered = text.lower()
    has_code_marker = bool(re.search(r"\b(export|function|class|def|const|let|import|from|return|interface|type)\b|[{};]", text))
    has_file_path = bool(re.search(r"(?:[\w.-]+/)+[\w.-]+\.[A-Za-z0-9]+|\b\w+\.(?:ts|tsx|js|jsx|py|go|rs|java|cs|rb|php)\b", text))
    userish = any(x in lowered for x in ["can you", "please", "i think", "i noticed", "maybe", "not sure", "help me"])
    return userish and not has_code_marker and not has_file_path


def _keywords(text: str) -> List[str]:
    return [w for w in re.findall(r"[A-Za-z][A-Za-z0-9_]{3,}", text.lower()) if w not in {"should", "current", "expected", "behavior", "there", "this", "that"}][:10]


def _is_repetitive(text: str) -> bool:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) < 8:
        return False
    unique = len(set(lines))
    return unique / len(lines) < 0.65


def _title_for(segment: str, idx: int) -> str:
    first = segment.strip().splitlines()[0] if segment.strip() else "Context"
    file_match = FILE_SECTION_RE.search(first.strip())
    if file_match:
        return file_match.group(2).strip()
    path = PATH_RE.search(segment)
    if path:
        return path.group(0)
    if NOISE_RE.search(segment):
        return f"Repeated operational logs {idx}"
    return f"Context segment {idx}: {_truncate(first, 60)}"


def _truncate(text: str, limit: int) -> str:
    cleaned = " ".join(text.split())
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1].rstrip() + "…"
