import json
import re
from pathlib import Path

from context_compiler import compile_agent_package
from context_compiler.render import render_agent, render_compact, render_json, render_max_savings


def _final_output(package) -> str:
    return "\n".join([render_agent(package), render_compact(package), render_max_savings(package)]).lower()


def _normalized(text: str) -> str:
    lines = [ln.rstrip() for ln in text.splitlines()]
    cleaned = []
    for line in lines:
        if line.strip() == "":
            if cleaned and cleaned[-1] != "":
                cleaned.append("")
        else:
            cleaned.append(line.strip())
    return "\n".join(cleaned).strip()


def test_noise_absent_from_final_output_even_if_not_explicitly_excluded():
    raw = Path("fixtures/messy_billing_bug/input.txt").read_text(encoding="utf-8")
    package = compile_agent_package(raw, mode="balanced")
    final = _final_output(package)

    assert "webhook received" not in final
    assert "package-lock.json" not in final
    assert "profileavatar" not in final
    assert final.count("invoice.updated") <= 1


def test_large_payload_summarized_not_raw_and_relevant_fields_preserved():
    raw = Path("fixtures/messy_billing_bug/input.txt").read_text(encoding="utf-8")
    package = compile_agent_package(raw, mode="balanced")
    final = _final_output(package)

    assert '"subscription"' not in final
    assert "subscription.plan=annual" in final
    assert "subscription.annualrenewaldate=2027-06-01" in final


def test_explicit_constraints_non_goals_and_test_instructions_preserved_across_variants():
    raw = Path("fixtures/messy_billing_bug/input.txt").read_text(encoding="utf-8")
    package = compile_agent_package(raw, mode="balanced")

    for variant in ["agent", "compact", "max_savings"]:
        text = package.variants.get(variant, "").lower()
        assert "preserve existing layout" in text
        assert "add or update nearby tests if relevant" in text
        assert "planbadge-only" in text or "avoid a planbadge-only fix" in text


def test_max_savings_keeps_critical_fields_and_risk_status_if_not_ready():
    raw = "Fix checkout crash. TypeError reading total at src/checkout/CartSummary.tsx:84."
    package = compile_agent_package(raw, mode="max_savings")
    max_text = package.variants.get("max_savings", "").lower()

    assert "task:" in max_text
    assert "current:" in max_text
    assert "evidence:" in max_text
    assert "cartsummary.tsx" in max_text
    if package.status.value != "ready":
        assert "risk:" in max_text or "status:" in max_text


def test_empty_and_whitespace_inputs_return_insufficient_exploration_package():
    p1 = compile_agent_package("")
    p2 = compile_agent_package("   \n\t")

    for package in [p1, p2]:
        assert package.status.value == "insufficient"
        assert package.package_type.value == "exploration"
        assert package.missing_information


def test_malformed_or_unusual_inputs_do_not_crash():
    samples = [
        "{ not: valid json, trailing: }",
        "| col1 | col2 |\n|---|---|\n| a | b |",
        "<root><item id='1'>value</item></root>",
        "```ts\nfunction a(){return 1}\n```\n```json\n{\"a\":1}\n```",
        "\u0000\u0001\u0002\u0003ABCDEF\ufffd\ufffd",
    ]
    for sample in samples:
        package = compile_agent_package(sample, mode="balanced")
        assert package.optimized_prompt
        assert package.status.value in {"ready", "usable_with_caution", "insufficient"}


def test_very_long_repeated_input_respects_budgets_and_dedupes_noise():
    raw = ("Fix checkout crash at src/checkout/CartSummary.tsx. Error: TypeError. " + "stripe.webhook received invoice.updated ") * 150
    package = compile_agent_package(raw, mode="aggressive")
    final = _final_output(package)

    assert package.token_report.compiled_input_tokens < package.token_report.original_input_tokens
    assert final.count("webhook received") <= 1


def test_json_schema_stable_required_keys_and_enums_as_strings():
    package = compile_agent_package("Fix checkout crash. Error: TypeError at src/checkout/CartSummary.tsx:84.")
    data = json.loads(render_json(package))

    required = [
        "status",
        "package_type",
        "task_type",
        "prompt_variant",
        "optimized_prompt",
        "context",
        "missing_information",
        "semantic_warnings",
        "preserved_requirements",
        "lost_requirements",
        "weakened_requirements",
        "hallucinated_requirements",
        "token_report",
        "recommended_action",
        "risk_report",
    ]
    for key in required:
        assert key in data

    assert isinstance(data["missing_information"], list)
    assert isinstance(data["semantic_warnings"], list)
    assert data["status"] in {"ready", "usable_with_caution", "insufficient"}
    assert data["package_type"] in {"execution", "exploration"}
    serialized = json.dumps(data)
    assert "TaskType." not in serialized
    assert "<" not in serialized


def test_token_report_honesty_fields_present():
    package = compile_agent_package("Fix typo.")
    report = package.token_report

    assert isinstance(report.original_input_tokens, int)
    assert isinstance(report.compiled_input_tokens, int)
    assert isinstance(report.input_savings_percent, float)
    assert report.savings_confidence in {"low", "medium", "high"}
    if report.compiled_input_tokens > report.original_input_tokens:
        assert report.input_savings_percent < 0


def test_snapshot_regressions_normalized_sections():
    fixtures = {
        "strong_bugfix": Path("tests/fixtures/strong_bugfix/input.txt").read_text(encoding="utf-8"),
        "weak_bugfix": Path("tests/fixtures/weak_bugfix/input.txt").read_text(encoding="utf-8"),
        "huge_api_payload": Path("tests/fixtures/huge_api_payload/input.txt").read_text(encoding="utf-8"),
        "noisy_logs": Path("tests/fixtures/noisy_logs/input.txt").read_text(encoding="utf-8"),
        "repeated_conversation": Path("tests/fixtures/repeated_conversation/input.txt").read_text(encoding="utf-8"),
    }

    snapshots = {
        "strong_bugfix": ["task:", "constraint:", "tests run"],
        "weak_bugfix": ["task:", "findings"],
        "huge_api_payload": ["subscription.plan=annual", "omitted metadata/irrelevant fields"],
        "noisy_logs": ["cartsummary.tsx", "expected 12.50 got 0.00"],
        "repeated_conversation": ["cartsummary.tsx", "typeerror"],
    }

    for name, raw in fixtures.items():
        package = compile_agent_package(raw, mode="balanced")
        text = _normalized(_final_output(package))
        for token in snapshots[name]:
            assert token in text


def test_snapshot_max_savings_and_insufficient_exploration_sections():
    strong = compile_agent_package(Path("tests/fixtures/strong_bugfix/input.txt").read_text(encoding="utf-8"), mode="max_savings")
    assert "task:" in _normalized(strong.variants.get("max_savings", "").lower())
    assert "constraint:" in _normalized(strong.variants.get("max_savings", "").lower())

    insufficient = compile_agent_package("")
    text = _normalized(_final_output(insufficient))
    assert "known:" in text
    assert "missing:" in text
    assert "instructions:" in text


def test_explicit_requirements_downgrade_ready_when_lost():
    raw = "Fix crash in src/a.ts. Preserve layout. Do not refactor unrelated files. Add tests."
    package = compile_agent_package(raw, mode="max_savings")
    if package.preservation.lost_requirements:
        assert package.status.value != "ready"
        assert any(w.warning_type == "lost_requirements" for w in package.semantic_warnings)
