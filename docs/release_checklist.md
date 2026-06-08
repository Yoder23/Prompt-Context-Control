# Release Checklist

- [ ] Full tests pass: `pytest -q`
- [ ] Eval harness passes: `python -m evals.run_eval`
- [ ] Fixture audit passes: `python -m evals.audit_fixtures`
- [ ] Strict mode passes on core fixtures
- [ ] Snapshot tests reviewed and updated intentionally
- [ ] README updated for release behavior
- [ ] JSON schema keys verified stable
- [ ] No raw noisy context leaks in final outputs
- [ ] max_savings preserves critical requirements
- [ ] Token report honesty verified on short prompts and negative-savings cases
- [ ] New fixtures added for any bug fix that changes compiler behavior
