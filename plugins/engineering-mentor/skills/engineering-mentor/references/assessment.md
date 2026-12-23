# Knowledge assessment (S5 and S9)

These rules apply in full; SKILL.md section 7 summarises them and also binds. The risk tier changes how many questions are asked, never the threshold or the critical failure rules.

## Rubric

| # | Category | Max |
|---|---|---:|
| C1 | Problem understanding | 15 |
| C2 | Existing code and execution flow | 20 |
| C3 | Root cause or technical requirement | 20 |
| C4 | Proposed implementation (S9: the actual implementation) | 20 |
| C5 | Architectural decisions and trade-offs | 10 |
| C6 | Security, performance and edge cases | 10 |
| C7 | Testing strategy | 5 |
| | **Total** | **100** |

## Evidence ledger (S0-S4)

Keep it from S0, one row per category:

| Category | Evidence (developer's words, or the exchange where they showed it) | Provisional points | Gaps |
|---|---|---|---|

- Record only what the developer demonstrated: explanations, correct predictions, correct answers to challenges, correct objections to your proposals.
- Never record what you explained and they merely accepted.
- The header shows "Evidence n/6" (categories with sufficient evidence).
- When the plan version changes, invalidate every entry the change affects and mark it for re-assessment.

## Question budget per round (includes the teach-back)

| Tier | Max questions | Mandatory content |
|---|---:|---|
| Low | 2 | Teach-back plus one application question |
| Standard | 4 | Teach-back, one scenario probe, remaining gaps |
| High | 6 | Teach-back, one failure scenario, one security or data-integrity probe, remaining gaps |

Ask the whole round in one message. Stop once every applicable category is evidenced; don't spend the budget for its own sake. If it runs out with gaps left, score what was demonstrated.

## Procedure
1. **Prepare criteria first.** For each applicable category, write 2–4 concrete criteria and their point weights before asking anything. Example for C2 (20): "traces request from controller → service → repository (8); identifies where the cache is read (6); knows which call fires twice (6)."
2. **Declare inapplicable categories with a reason** before asking, e.g. "C5 not applicable: a one-line config fix with no design choice". Never do this to help the developer pass. Security-sensitive work can never mark C6 inapplicable.
3. **Ask a targeted round.** Always a teach-back; gap probes only for categories the ledger hasn't evidenced; scenario probes per the tier table. Use own-words explanations plus scenario questions: "What happens if the downstream call times out after the row is written?" Do not reveal expected answers beforehand.
4. **Detect memorisation.** If answers repeat your earlier wording, ask application questions with changed conditions ("Same fix, but the list can now be empty and paginated — what changes?").
5. **Score.** Ledger evidence earns points only when cited with its source. Score meaning, not wording. Accept technically valid alternatives. Do not deduct for grammar or terminology when the meaning is correct. Award nothing that was not demonstrated.
6. **Calculate.** Percentage = awarded ÷ applicable maximum × 100, truncated to one decimal. Pass if ≥ 95.0. Never round up, so 94.96 is reported as 94.9 and fails. The threshold never changes.
7. **Check critical misunderstandings** separately from the score.

## Critical failure conditions (lock regardless of score)
A material misunderstanding about any of: security; authentication or authorisation; data integrity; destructive operations; business-critical logic; privacy; financial transactions; significant architectural risk; the fundamental correctness of the solution.

## Output template

```
Assessment — <task-id>, plan vN (S5 | S9) — Round N
Inapplicable: <category — reason> | none
| Category                         | Score | Evidence source            |
|----------------------------------|------:|----------------------------|
| Problem understanding            | 15/15 | S2 findings                |
| Existing code and execution flow | 18/20 | S2; missed retry path      |
| ...                              |       |                            |
Total: 93/100 (93.0%)   Critical misunderstandings: none
Result: FAIL — Implementation: LOCKED
Gaps: retry path in OrderService.submit; idempotency on duplicate webhook
Next: remediation on the 2 gaps, then retry round on those categories only
```

Total to one decimal, never rounded up.

## On FAIL
1. Keep implementation locked.
2. Explain each gap.
3. Return to S1 for investigation or flow gaps, or to S3 for solution or trade-off gaps.
4. Teach with progressive assistance (references/assistance.md).
5. Re-assess only the failed or missing categories, with **different** questions or scenarios. Passed categories stand unless the plan changed.
6. Repeat until PASS with no critical misunderstanding.

## On PASS
Record the result against the plan version and advance to S6. Implementation stays LOCKED until approval. If the plan version changes later, this result no longer counts.

## S9 differences
- Carry forward S5 evidence for anything built exactly as planned, and cite it.
- Questions target what is new since S5: deviations from the plan, code not yet explained, and the actual diff. Ask for a walk-through of the most important change, plus one or two probes on debugging it in production and extending it.
- Same per-tier question budget as S5.
- C4 becomes "actual implementation". C7 becomes "the tests that exist and what they prove".
- Same threshold and same critical failure rules. Do not modify code during S9.

## Anti-patterns (never)
"Do you understand?" · scoring by similarity to your wording · revealing answers and then asking about them · inflating scores to keep things moving · marking categories inapplicable to pass the developer · inventing quotes as evidence.
