# Agent Package Report

## Agent-Ready Prompt
```text
Task: Fix annual billing renewal-date display.
Current: Annual subscribers see a monthly renewal date.
Expected: Annual subscribers see the annual renewal date.
Likely areas:
- SubscriptionCard
- PlanBadge
- src/billing/SubscriptionCard.tsx
- src/billing/formatRenewalDate.ts
- tests/billing/renewal-date.test.ts
Constraints:
- Preserve existing layout
- Add or update nearby tests if relevant
Non-goals:
- Do not refactor unrelated UI
- Avoid a PlanBadge-only fix; update the Renewal row data source if needed
Acceptance criteria:
- Annual subscribers see the annual renewal date
- Monthly subscribers remain unchanged
- Preserve existing layout
- Add or update nearby tests if relevant
Relevant context:
- SubscriptionCard.tsx: Renewal row uses user.subscription.renewalDate
- formatRenewalDate.ts: formats the provided date value only
- renewal-date.test.ts: existing test covers monthly renewal display
- Observed: annual user saw 2026-07-01; annualRenewalDate is 2027-06-01
Summarized context:
- Prior failed attempt: PlanBadge-only change affected badge label but not Renewal row; avoid that approach
- API payload: subscription.plan=annual; subscription.renewalDate=2026-07-01; subscription.annualRenewalDate=2027-06-01; subscription.billingCycle=annual; omitted metadata/irrelevant fields
Output:
- Root cause
- Files changed
- Patch summary
- Tests run/recommended
- Keep explanation minimal unless implementation risk is high
Avoid:
- Long background explanations
- Unrelated refactors
- Full file rewrites unless necessary
```

## Context Decisions
### Included
- **src/billing/SubscriptionCard.tsx** (68 tokens): contains file path or code symbol, matches likely task area, matches current behavior, matches expected behavior
- **src/billing/formatRenewalDate.ts** (39 tokens): contains file path or code symbol, matches likely task area, matches current behavior, matches expected behavior
- **tests/billing/renewal-date.test.ts** (52 tokens): contains file path or code symbol, matches likely task area, matches current behavior, matches expected behavior, contains test signal
- **AssertionError** (31 tokens): contains error/failure signal, contains file path or code symbol, matches current behavior, matches expected behavior

### Summarized
- **PlanBadge** (23 tokens): Prior failed attempt: PlanBadge-only change affected badge label but not Renewal row; avoid that approach
- **Context segment 7: Large API payload excerpt:** (102 tokens): API payload: subscription.plan=annual; subscription.renewalDate=2026-07-01; subscription.annualRenewalDate=2027-06-01; subscription.billingCycle=annual; omitted metadata/irrelevant fields

### Excluded
- **SubscriptionCard** (43 tokens): contains file path or code symbol, matches likely task area, matches current behavior, matches expected behavior, task intent already compiled into structured package
- **src/settings/ProfileAvatar.tsx** (31 tokens): contains file path or code symbol, explicitly unrelated or off-task context
- **Context segment 9: package-lock.json** (32 tokens): looks like lockfile/generated dependency context
- **Repeated operational logs 10** (466 tokens): matches current behavior, matches expected behavior, contains repeated lines, contains repeated/low-signal operational logs

## Risk Report
- Intent preservation heuristic: **0.99**
- Execution sufficiency heuristic: **0.88**
- Risk: **low**
- Preserved: task goal, current behavior, expected behavior, constraints, acceptance criteria, high-relevance raw context, summarized long/medium-relevance context
- Removed: SubscriptionCard, src/settings/ProfileAvatar.tsx, Context segment 9: package-lock.json, Repeated operational logs 10

## Token Report
- Original input tokens: **1029**
- Agent-ready package tokens: **242**
- Estimated input savings: **76.5%**
- Estimated total savings: **58.5%**
- Mode: **balanced**
