from context_compiler import compile_agent_package
from context_compiler.handoff import select_handoff_prompt, token_overhead_breakdown
from context_compiler.render import render_agent
from context_compiler.tokenizer import estimate_tokens
from tools.external_validation import _select_handoff_prompt


def test_select_handoff_prompt_enforces_strict_dominance_for_weak_prompt():
    raw = "Fix the bug."
    package = compile_agent_package(raw, mode="balanced", target_agent="codex")

    selected = select_handoff_prompt(raw, package, strict_dominance=True)

    assert estimate_tokens(selected) <= estimate_tokens(raw)


def test_token_overhead_breakdown_counts_metadata_for_non_ready_agent_render():
    raw = "Fix checkout crash. TypeError reading total at src/checkout/CartSummary.tsx:84."
    package = compile_agent_package(raw, mode="balanced", target_agent="codex")

    agent_render = render_agent(package)
    metrics = token_overhead_breakdown(raw, agent_render)

    assert package.status.value != "ready"
    assert metrics["metadata_tokens"] > 0
    assert metrics["full_output_tokens"] >= metrics["metadata_tokens"]


def test_external_validation_selector_matches_shared_selector():
    raw = "Fix invoice total rounding in src/billing.py. Expected 108.25 not 108.00. Keep API stable."
    package = compile_agent_package(raw, mode="balanced", target_agent="codex")

    shared = select_handoff_prompt(raw, package, strict_dominance=True)
    tool_level = _select_handoff_prompt(raw, package)

    assert shared == tool_level
