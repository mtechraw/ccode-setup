# Risk tiers

SKILL.md section 3 binds. This file adds examples.

## Examples

| Task | Tier | Why |
|---|---|---|
| Fix a typo in a UI label | Low | Localised, no boundary change, trivial revert |
| Add a missing null check in one private helper, with a test | Low | Isolated; callers see no new behaviour |
| Test-only change | Low | No production behaviour change |
| New filter on a list endpoint, one service | Standard | Business logic in one module |
| Fix a wrong total in an invoice view | High | Money |
| Add a column to a table | High | Schema change / migration |
| Change a response field in a public API | High | Public contract |
| Retry logic around a payment webhook | High | Money, concurrency, idempotency |
| Change a timeout in production config | High | Production config |
| "Small" change to a permission check | High | Authorisation; size does not matter |

## Rules in practice
- Classify at S0 and write the reason in one line: `Tier: Standard (touches query layer; no auth or schema change)`.
- New evidence in S1-S8 can raise the tier. Say so, show the evidence, and apply the higher tier's budget and skills from then on. A tier raised after S5 means the assessment must cover the new High-tier probe before S6.
- Never lower the tier in the same task. If the developer argues it was misclassified, accept only factual evidence that no trigger applies, and state it.
- Low tier may combine S1-S4 into one or two exchanges, but each exit condition must still be met explicitly and visibly.

## What never changes with the tier
95.0% threshold · critical failure rules · `APPROVE IMPLEMENTATION` · read-only before S7 · the S8 blind-spot sweep · S9.
