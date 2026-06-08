import json

from context_compiler import compile_agent_package
from context_compiler.task_normalizer import normalize_task
from context_compiler.render import render_json


def test_any_prompt_normalizes_to_canonical_object():
    task = normalize_task("Can you help with this code issue?")
    assert task.goal
    assert task.task_type.value in {
        "bugfix",
        "refactor",
        "test_generation",
        "code_review",
        "debugging",
        "feature",
        "documentation",
        "migration",
        "performance",
        "security",
        "general_coding",
    }


def test_unclear_prompt_defaults_to_general_coding():
    task = normalize_task("Please do something with this project.")
    assert task.task_type.value == "general_coding"


def test_mode_progressively_shortens_package_for_noisy_input():
    raw = (
        "Fix checkout crash in src/checkout/CartSummary.tsx. Error: TypeError reading total. "
        + "stripe.webhook received invoice.updated " * 40
    )
    safe = compile_agent_package(raw, mode="safe")
    balanced = compile_agent_package(raw, mode="balanced")
    aggressive = compile_agent_package(raw, mode="aggressive")
    max_savings = compile_agent_package(raw, mode="max_savings")

    assert safe.token_report.compiled_input_tokens >= balanced.token_report.compiled_input_tokens
    assert balanced.token_report.compiled_input_tokens >= aggressive.token_report.compiled_input_tokens
    assert aggressive.token_report.compiled_input_tokens >= max_savings.token_report.compiled_input_tokens


def test_task_specific_output_policy_bugfix_and_review():
    bugfix = compile_agent_package("Fix crash in src/app.ts. Error: TypeError")
    review = compile_agent_package("Code review src/auth/session.ts for high-confidence issues.")
    assert "Root cause" in bugfix.output_policy["format"]
    assert any("high-confidence" in x.lower() for x in review.output_policy["format"])


def test_dedupe_removes_repeated_narrative_from_context():
    raw = "Can you fix checkout crash? It crashes on submit. Please fix checkout crash. Error: TypeError at src/checkout/CartSummary.tsx:84"
    package = compile_agent_package(raw)
    combined = "\n".join(seg.content for seg in package.included_context)
    assert "Please fix checkout crash" not in combined
    assert "TypeError" in package.optimized_prompt


def test_preservation_lost_requirements_prevents_ready():
    raw = "Fix crash. Expected behavior: works correctly. Do not change API."
    package = compile_agent_package(raw)
    if package.preservation.lost_requirements:
        assert package.status.value != "ready"


def test_json_contains_variants_and_token_report_fields():
    package = compile_agent_package("Fix checkout crash in src/checkout/CartSummary.tsx. Error: TypeError")
    data = json.loads(render_json(package))
    assert "variants" in data
    assert "token_report" in data
    for key in [
        "compiled_input_tokens",
        "input_savings_percent",
        "estimated_output_savings_percent",
        "optimization_cost_estimate",
        "net_savings_estimate",
        "recommended_mode",
    ]:
        assert key in data["token_report"]


def test_max_savings_variant_present_and_short():
    raw = "Fix checkout crash in src/checkout/CartSummary.tsx. Error: TypeError reading total on submit."
    package = compile_agent_package(raw, mode="max_savings")
    assert "max_savings" in package.variants
    assert len(package.variants["max_savings"]) <= len(package.variants["agent"])


def test_short_prompt_recommends_lightweight_or_reports_negative_savings():
    package = compile_agent_package("Fix typo.")
    assert package.token_report.recommended_mode in {"none_or_lightweight", "safe", "balanced", "aggressive"}
    if package.token_report.input_savings_percent < 0:
        assert any(w.warning_type == "negative_input_savings" for w in package.semantic_warnings)
