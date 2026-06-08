# Fixture Authoring Guide

## Purpose
Fixtures should validate final compiled behavior, not just include/exclude buckets.

## Files per fixture
- input.txt: realistic prompt/context payload
- expected_status.txt: ready|usable_with_caution|insufficient
- expected_package_type.txt: execution|exploration
- expected_requirements.txt: explicit requirements that must appear in rendered packages
- expected_include.txt: key evidence expected in included/summarized/final outputs
- expected_exclude.txt: optional only; use for explicit absence assertions when applicable
- expected_max_tokens.txt: rough upper bound for compiled input tokens

## Writing input.txt
- Include realistic noise if needed (logs, payloads, stack traces)
- Include explicit constraints/non-goals when testing preservation
- Keep one task per fixture

## Writing expected_requirements.txt
- Use concrete phrases from input/output
- Prefer lines like:
  - preserve existing layout
  - add or update nearby tests if relevant
  - do not refactor unrelated files
- Avoid vague tokens like target, scope, thing, stuff

## Writing expected_include.txt
- Add high-signal evidence only:
  - error message
  - file path
  - failing test phrase
  - important payload fields

## Writing expected_exclude.txt
- Use when you need explicit absence checks
- If content may be silently omitted before exclusion bucketing, verify final-output absence in tests

## Summary vs exclusion
- Large payloads may be summarized rather than excluded
- Old failed attempts may be summarized as caution notes
- Silent omission is valid if final rendered packages are clean

## Avoid stale expectations
- Run:
  - pytest -q
  - python -m evals.run_eval
  - python -m evals.audit_fixtures
- Update expectations only when behavior changes are intentional
- Do not make tests green by clearing expectations that should be validated elsewhere

## Final-output absence checks
- Validate rendered agent/compact/max_savings variants
- Assert noisy logs, lockfile content, and unrelated file snippets are absent from final outputs

## Good vs bad examples
Good:
- expected_requirements.txt contains "preserve existing layout"
- expected_include.txt contains "src/checkout/CartSummary.tsx"

Bad:
- expected_requirements.txt contains "target"
- expected_include.txt contains malformed literal "`n"
- expected_exclude.txt cleared without alternative final-output absence test
