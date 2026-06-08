import json
from context_compiler import compile_agent_package
from context_compiler.render import render_json, render_agent


def test_billing_bug_compiles():
    raw = """
    The billing page is broken for annual users. They are seeing monthly renewal dates.
    It might be in SubscriptionCard. Do not break layout. Update nearby tests if needed.
    Error: expected annualRenewalDate but got renewalDate.
    """
    package = compile_agent_package(raw, target_agent="claude-code", mode="balanced")
    assert "Task:" in package.optimized_prompt
    assert package.task.task_type.value == "bugfix"
    assert package.risk_report.intent_preservation_score >= 0.8
    assert package.token_report.original_input_tokens > 0


def test_bugfix_classification_beats_test_generation_when_fix_and_tests_present():
    raw = "Fix the login bug and update tests if needed. Users get a 500 error after password reset."
    package = compile_agent_package(raw)
    assert package.task.task_type.value == "bugfix"


def test_refactor_preserves_invariants():
    raw = "Refactor the payment parser. Keep public API behavior unchanged and avoid broad rewrites."
    package = compile_agent_package(raw, mode="safe")
    prompt = package.optimized_prompt.lower()
    assert package.task.task_type.value == "refactor"
    assert "behavior" in prompt
    assert "avoid broad rewrites" in prompt or "broad" in prompt


def test_test_generation_has_test_specific_output_policy():
    raw = "Add tests for formatRenewalDate covering monthly and annual plans."
    package = compile_agent_package(raw)
    assert package.task.task_type.value == "test_generation"
    assert "Test cases added" in package.optimized_prompt


def test_lockfiles_are_excluded():
    raw = """
    Fix annual billing renewal date.

    package-lock.json
    {"lockfileVersion": 3, "packages": {"node_modules/react": {}}}
    """
    package = compile_agent_package(raw, mode="balanced")
    excluded_text = "\n".join(seg.content for seg in package.excluded_context).lower()
    assert "package-lock" in excluded_text


def test_repeated_noisy_context_not_included_raw():
    raw = """
    Fix billing page for annual users seeing monthly renewal date. Maybe SubscriptionCard.

    Annual user saw Renewal: 2026-07-01 even though annualRenewalDate is 2027-06-01.
    stripe.webhook received invoice.updated
    stripe.webhook received invoice.updated
    stripe.webhook received invoice.updated
    stripe.webhook received invoice.updated
    """
    package = compile_agent_package(raw, mode="balanced")
    included_raw = "\n".join(seg.content for seg in package.included_context)
    assert included_raw.count("stripe.webhook") <= 1
    assert any("webhook" in seg.content.lower() for seg in package.excluded_context + package.summarized_context)


def test_layout_constraint_is_normalized_and_not_duplicated_as_non_goal():
    raw = "Annual users see monthly renewal date. Please do not mess with the layout."
    package = compile_agent_package(raw)
    assert "Preserve existing layout" in package.task.constraints
    assert "Preserve existing layout" not in package.task.non_goals


def test_aggressive_mode_warns_on_underspecified_bugfix():
    raw = "Fix the broken thing in the dashboard."
    package = compile_agent_package(raw, mode="aggressive")
    assert package.risk_report.warnings


def test_short_prompt_can_report_negative_savings_honestly():
    raw = "Fix annual billing renewal date."
    package = compile_agent_package(raw)
    assert package.token_report.original_input_tokens > 0
    assert isinstance(package.token_report.estimated_input_savings_percent, float)


def test_safe_mode_preserves_more_raw_context_than_aggressive():
    raw = """
    Fix billing annual renewal date bug.

    src/billing/SubscriptionCard.tsx passes user.subscription.renewalDate into PlanBadge.
    Annual user saw Renewal: 2026-07-01 even though annualRenewalDate is 2027-06-01.
    """
    safe = compile_agent_package(raw, mode="safe")
    aggressive = compile_agent_package(raw, mode="aggressive")
    assert len(safe.included_context) >= len(aggressive.included_context)


def test_json_output_valid_and_contains_all_sections():
    package = compile_agent_package("Fix annual billing renewal date. It may be in SubscriptionCard.")
    data = json.loads(render_json(package))
    for key in ["optimized_prompt", "task", "included_context", "summarized_context", "excluded_context", "output_policy", "risk_report", "token_report"]:
        assert key in data


def test_agent_render_only_returns_prompt():
    package = compile_agent_package("Fix annual billing renewal date. It may be in SubscriptionCard.")
    rendered = render_agent(package)
    assert rendered.startswith("Task:")
    assert "# Agent Package" not in rendered


def test_compiled_intro_narrative_is_not_echoed_as_raw_context():
    raw = """
    Please help me fix the billing page. Annual users are seeing monthly renewal dates even though they are on annual plans.
    Preserve the layout and update nearby tests if needed.

    src/billing/SubscriptionCard.tsx passes user.subscription.renewalDate into PlanBadge.
    """
    package = compile_agent_package(raw, mode="balanced")
    raw_context = "\n".join(seg.content for seg in package.included_context)
    assert "Please help me fix" not in raw_context


def test_compact_render_is_shorter_than_agent_render_for_messy_prompt():
    from context_compiler.render import render_compact
    raw = open("examples/messy_billing_bug.txt", encoding="utf-8").read()
    package = compile_agent_package(raw, mode="balanced")
    assert len(render_compact(package)) < len(render_agent(package))


def test_messy_fixture_has_positive_token_savings():
    raw = open("fixtures/messy_billing_bug/input.txt", encoding="utf-8").read()
    package = compile_agent_package(raw, mode="balanced")
    assert package.token_report.estimated_input_savings_percent > 40
    excluded_text = "\n".join(seg.content for seg in package.excluded_context).lower()
    assert "package-lock" in excluded_text
    assert "stripe.webhook" in excluded_text


def test_large_api_payload_is_summarized_not_included_raw():
    raw = open("fixtures/messy_billing_bug/input.txt", encoding="utf-8").read()
    package = compile_agent_package(raw, mode="balanced")
    summarized = "\n".join(seg.content for seg in package.summarized_context).lower()
    included = "\n".join(seg.content for seg in package.included_context).lower()
    assert '"subscription"' in summarized
    assert '"irrelevantfieldc"' not in included


def test_nearby_test_instruction_is_preserved_exactly():
    raw = "Fix billing renewal date. If there are nearby tests, update them."
    package = compile_agent_package(raw)
    assert "Add or update nearby tests if relevant" in package.task.constraints
    assert "Add or update nearby tests if relevant" in package.task.acceptance_criteria


def test_likely_areas_filter_error_names_and_unrelated_symbols():
    raw = open("fixtures/messy_billing_bug/input.txt", encoding="utf-8").read()
    package = compile_agent_package(raw)
    assert "AssertionError" not in package.task.likely_areas
    assert "ProfileAvatar" not in package.task.likely_areas


def test_file_header_and_body_are_merged_into_one_context_segment():
    raw = open("fixtures/messy_billing_bug/input.txt", encoding="utf-8").read()
    package = compile_agent_package(raw)
    titles = [seg.title for seg in package.included_context]
    assert "src/billing/SubscriptionCard.tsx" in titles
    subscription_segments = [seg for seg in package.included_context if seg.title == "src/billing/SubscriptionCard.tsx"]
    assert len(subscription_segments) == 1
    assert "export function SubscriptionCard" in subscription_segments[0].content


def test_api_payload_summary_extracts_relevant_fields():
    raw = open("fixtures/messy_billing_bug/input.txt", encoding="utf-8").read()
    package = compile_agent_package(raw)
    summaries = "\n".join(seg.summary or "" for seg in package.summarized_context)
    assert "subscription.plan=annual" in summaries
    assert "subscription.renewalDate=2026-07-01" in summaries
    assert "subscription.annualRenewalDate=2027-06-01" in summaries
    assert "irrelevantFieldC" not in summaries


def test_old_failed_attempt_becomes_summary_and_non_goal():
    raw = open("fixtures/messy_billing_bug/input.txt", encoding="utf-8").read()
    package = compile_agent_package(raw)
    summaries = "\n".join(seg.summary or "" for seg in package.summarized_context)
    assert "PlanBadge-only" in summaries
    assert any("PlanBadge-only" in ng for ng in package.task.non_goals)


def test_compact_quality_preserves_execution_critical_terms():
    from context_compiler.render import render_compact
    raw = open("fixtures/messy_billing_bug/input.txt", encoding="utf-8").read()
    compact = render_compact(compile_agent_package(raw)).lower()
    for term in ["annualrenewaldate", "renewaldate", "subscriptioncard", "monthly subscribers remain unchanged", "preserve existing layout", "add or update nearby tests"]:
        assert term.lower() in compact


def test_reliability_fix_the_bug_is_insufficient_exploration():
    package = compile_agent_package("Fix the bug.")
    assert package.status.value == "insufficient"
    assert package.package_type.value == "exploration"


def test_reliability_checkout_crash_is_usable_with_caution_missing_expected():
    raw = "Fix checkout crash. TypeError reading total at src/checkout/CartSummary.tsx:84."
    package = compile_agent_package(raw)
    assert package.status.value == "usable_with_caution"
    missing_fields = [item.field for item in package.missing_information]
    assert "expected_behavior" in missing_fields


def test_reliability_strong_bugfix_is_ready_execution():
    raw = """
    Fix billing renewal date mismatch in src/billing/SubscriptionCard.tsx.
    Current: Annual subscribers see renewalDate instead of annualRenewalDate.
    Expected: Annual subscribers see annualRenewalDate while monthly remains unchanged.
    Constraints: preserve existing layout and keep public API unchanged.
    Failing test: BillingSummary annual plan expected 2027-06-01 but got 2026-07-01.
    """
    package = compile_agent_package(raw)
    assert package.status.value == "ready"
    assert package.package_type.value == "execution"


def test_reliability_refactor_without_invariants_is_usable_with_caution():
    raw = "Refactor checkout totals calculator in src/checkout/calcTotals.ts to reduce duplication."
    package = compile_agent_package(raw)
    assert package.status.value == "usable_with_caution"


def test_reliability_refactor_with_invariants_is_ready():
    raw = "Refactor checkout totals calculator in src/checkout/calcTotals.ts and preserve public API behavior."
    package = compile_agent_package(raw)
    assert package.status.value == "ready"


def test_reliability_test_generation_without_target_is_not_ready():
    raw = "Add tests for renewal date behavior including annual and monthly cases."
    package = compile_agent_package(raw)
    assert package.status.value in {"insufficient", "usable_with_caution"}


def test_reliability_test_generation_with_target_and_cases_is_ready():
    raw = "Add tests for src/billing/formatRenewalDate.ts covering annual, monthly, null and invalid date cases."
    package = compile_agent_package(raw)
    assert package.status.value == "ready"
    assert package.package_type.value == "execution"


def test_reliability_generic_expected_behavior_is_flagged():
    raw = "Fix checkout crash. Error: TypeError at src/checkout/CartSummary.tsx:84. Expected behavior is restored."
    package = compile_agent_package(raw)
    warning_types = [warning.warning_type for warning in package.semantic_warnings]
    assert "generic_expected_behavior" in warning_types


def test_reliability_exploration_prompt_includes_required_sections():
    package = compile_agent_package("Fix the bug.")
    prompt = package.optimized_prompt
    assert "Known:" in prompt
    assert "Missing:" in prompt
    assert "Instructions:" in prompt
    assert "Output:" in prompt


def test_reliability_json_includes_reliability_fields():
    package = compile_agent_package("Fix the bug.")
    data = json.loads(render_json(package))
    for key in ["status", "package_type", "missing_information", "semantic_warnings", "recommended_action"]:
        assert key in data
