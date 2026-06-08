from __future__ import annotations

from .models import OptimizationMode, TokenBudget


BUDGETS = {
    OptimizationMode.SAFE: TokenBudget(
        max_prompt_tokens=900,
        max_raw_context_tokens=1400,
        max_summarized_context_tokens=600,
        max_acceptance_criteria_count=8,
        max_output_policy_length=8,
        include_threshold=0.08,
        summarize_threshold=0.03,
    ),
    OptimizationMode.BALANCED: TokenBudget(
        max_prompt_tokens=650,
        max_raw_context_tokens=900,
        max_summarized_context_tokens=420,
        max_acceptance_criteria_count=6,
        max_output_policy_length=6,
        include_threshold=0.11,
        summarize_threshold=0.05,
    ),
    OptimizationMode.AGGRESSIVE: TokenBudget(
        max_prompt_tokens=460,
        max_raw_context_tokens=520,
        max_summarized_context_tokens=300,
        max_acceptance_criteria_count=5,
        max_output_policy_length=5,
        include_threshold=0.15,
        summarize_threshold=0.07,
    ),
    OptimizationMode.MAX_SAVINGS: TokenBudget(
        max_prompt_tokens=300,
        max_raw_context_tokens=260,
        max_summarized_context_tokens=180,
        max_acceptance_criteria_count=4,
        max_output_policy_length=4,
        include_threshold=0.2,
        summarize_threshold=0.1,
    ),
}


def get_budget(mode: OptimizationMode | str, max_input_tokens: int | None = None) -> TokenBudget:
    parsed_mode = OptimizationMode(mode)
    budget = BUDGETS[parsed_mode]
    if not max_input_tokens:
        return budget
    cap = max(120, int(max_input_tokens))
    return TokenBudget(
        max_prompt_tokens=min(budget.max_prompt_tokens, cap),
        max_raw_context_tokens=min(budget.max_raw_context_tokens, cap),
        max_summarized_context_tokens=min(budget.max_summarized_context_tokens, max(80, cap // 2)),
        max_acceptance_criteria_count=budget.max_acceptance_criteria_count,
        max_output_policy_length=budget.max_output_policy_length,
        include_threshold=budget.include_threshold,
        summarize_threshold=budget.summarize_threshold,
    )
