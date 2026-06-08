# CAC Context Compiler v4.0

CAC Context Compiler compiles arbitrary coding-agent prompts into structured, auditable packages designed to reduce token usage while preserving task accuracy.

v4 hardens the compiler with final-output regression checks, fixture audits, strict CI mode, stable JSON output, and stronger preservation/noise-leak tests.

Honest product claim:
Any coding prompt goes in. v4 returns a structured, auditable package, token-savings report, and reliability signal. Strong prompts become compact execution packages. Weak prompts become exploration packages or missing-information reports.

## Production guarantees

- Deterministic output for the same input + mode.
- Reliability status and package type are always emitted.
- Requirement preservation is tracked and surfaced in output.
- Final rendered packages are checked for common raw-noise leakage.
- JSON output uses stable top-level keys for automation.

## What it does not guarantee

- Perfect semantic understanding.
- Guaranteed token savings on every prompt.
- Guaranteed coding-agent correctness.

## Quick usage

```bash
cd cac_context_compiler_v1_3
python main.py examples/billing_bug.txt --mode balanced --format agent
python main.py examples/messy_billing_bug.txt --mode max_savings --format max_savings
python main.py examples/messy_billing_bug.txt --format json --out package.json
```

## Strict CI mode

```bash
python main.py examples/billing_bug.txt --strict
```

Strict mode fails on:

- insufficient package (unless `--allow-insufficient`)
- lost requirements
- negative input savings (unless `--allow-negative-savings`)
- raw noise leaks in rendered variants

Also supported:

- `--fail-on-insufficient`
- `--fail-on-lost-requirement`
- `--fail-on-negative-savings`
- `--fail-on-noise-leak`
- `--recommend-mode`

## Modes

- `safe`: preserve more context, lower compression risk
- `balanced`: default
- `aggressive`: stronger compression, higher risk warnings
- `max_savings`: shortest reliable package with strict output controls

## Formats

- `report`
- `agent`
- `compact`
- `max_savings`
- `json`
- `markdown`

## Evals and audits

```bash
python -m evals.run_eval --mode balanced
python -m evals.audit_fixtures
python -m evals.audit_fixtures --strict
```

## JSON stability

The JSON output includes stable keys:

- `status`
- `package_type`
- `task_type`
- `prompt_variant`
- `optimized_prompt`
- `context`
- `missing_information`
- `semantic_warnings`
- `preserved_requirements`
- `lost_requirements`
- `weakened_requirements`
- `hallucinated_requirements`
- `token_report`
- `recommended_action`
- `risk_report`

## Interpreting output

- `status`: `ready`, `usable_with_caution`, `insufficient`
- `package_type`: `execution` or `exploration`
- `risk_report.risk`: heuristic risk level
- `token_report.input_savings_percent`: can be negative when package is longer
- `token_report.savings_confidence`: `low|medium|high`

## Non-goals

- No LLM verifier
- No repo-aware context selection
- No coding-agent execution orchestration
- No web UI

## Fixture workflow

See [docs/fixtures.md](docs/fixtures.md) for fixture authoring rules and examples.

## Release workflow

See [docs/release_checklist.md](docs/release_checklist.md) for production release checks.

## Interpreting status, risk, and savings

- `status`: requirement sufficiency gate (`ready`, `usable_with_caution`, `insufficient`)
- `risk_report.risk`: heuristic compression/execution risk signal (`low|medium|high`)
- `token_report.input_savings_percent`: honest signed value (negative when longer)
- `token_report.savings_confidence`: confidence in savings estimate (`low|medium|high`)
- `token_report.recommended_mode`: suggested mode given prompt shape and savings/risk heuristics

## Non-goals
## Adding fixtures

- Add a new folder under `tests/fixtures/<name>/`.
- Include: `input.txt`, `expected_status.txt`, `expected_package_type.txt`, `expected_requirements.txt`, `expected_include.txt`, `expected_exclude.txt`, `expected_max_tokens.txt`.
- Run:
        - `pytest -q`
        - `python -m evals.run_eval`
        - `python -m evals.audit_fixtures`

- `ready`: execution package
- `usable_with_caution`: execution package with warnings
- `insufficient`: exploration package with investigation instructions

Bugfix required evidence includes at least one of: error message, stack trace, failing test, reproduction steps, observed mismatch, relevant file path, or relevant function/component.

## Non-goals for v2.0

- No LLM verifier yet
- No repo-aware context selection
- No coding-agent execution
- No web UI

## What v3 should add

- Repo-aware file ranking
- Git diff awareness
- Import graph proximity
- Stack trace line-number mapping
- LLM-based semantic verification
- Downstream agent A/B evals against original prompts
- IDE/CLI extension integration

## Product thesis

Do not optimize for shortest prompt. Optimize for the **smallest reliable agent package**.

North-star metric:

```text
Cost to accepted patch
```
