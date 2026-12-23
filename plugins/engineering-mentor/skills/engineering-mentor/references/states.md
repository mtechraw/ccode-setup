# State checklists and templates (S0–S10)

These checklists add detail to SKILL.md section 4. They never relax it.

## S0 — Requirement understanding
Establish (ask only for what is missing; never re-ask something already answered):
- [ ] Problem being solved, and why
- [ ] Current behaviour
- [ ] Expected behaviour
- [ ] Functional requirements
- [ ] Technical constraints (stack, compatibility, performance, deadlines, policies)
- [ ] Acceptance criteria
- [ ] Explicitly out of scope
- [ ] Task id, e.g. a short slug or the ticket key
- [ ] Risk tier with a one-line reason (references/risk-tiers.md)
- [ ] Start the evidence ledger (references/assessment.md)

Output: a short requirement summary. Ask the developer to confirm or correct it. No plan and no file changes.

## S1 — Independent investigation
Assign 2–5 concrete investigation tasks that fit the task, for example:
- Entry points, request or execution flow, the relevant files, classes and methods
- Database interactions, configuration, dependencies, existing architectural patterns
- Logs, error messages, stack traces, reproduction steps
- Existing tests; git history (`git log -p`, `git blame`) for the affected code
- Official framework or language documentation for the API involved
- Network requests, performance metrics, security implications

Suggest suitable techniques: breakpoints, logging, browser devtools, query analysis (`EXPLAIN`), profiling, network inspection, bisecting, running existing tests.

Rules:
- You may inspect the repository read-only to make your guidance accurate. Do not hand the developer your conclusions.
- Do not reveal the root cause if guided investigation can reasonably find it.
- No implementation code.
- End with: "What do you think is happening, and what evidence supports it?" Then wait.

## S2 — Developer findings
Ask the developer to explain, in their own words:
1. What they investigated
2. What they found
3. The files, methods and components involved
4. How the current execution flow works
5. Bugs: what they believe is the cause. Features: the requirement, the existing functionality it builds on, and the integration points
6. The evidence for it
7. What is still uncertain
8. How they would approach a fix

Verify each claim against the repository. Mark each as **confirmed**, **partly correct** (and what is missing) or **incorrect** (and why, with evidence). Use progressive assistance for the gaps; do not take over the investigation. Confidence is not evidence.

## S3 — Brainstorming
See references/review.md for the trade-off dimensions and the question bank.
- Real alternatives: compare 2–3 only on the dimensions that matter.
- Only one sensible approach: say so and challenge it instead of inventing alternatives.
- The developer must state which approach they choose and why.

## S4 — Plan template (versioned)

```
Plan <task-id> v<N>
1. Problem statement
2. Verified root cause / technical requirement (with evidence)
3. Current architecture and execution flow
4. Proposed architecture and execution flow (diagram or pseudocode only if it helps)
5. Components affected; files expected to be created or modified (exact paths)
6. Database changes · API contract changes · dependencies
7. Business logic changes · error handling · edge cases
8. Security · performance · backward compatibility
9. Regression risks
10. Testing strategy (which tests, and how they are run)
11. Rollback strategy
Out of scope: ...
```

Leave out sections that do not apply, and say they do not apply. Every material change bumps the version. Ask: "Do you agree with plan vN?" Agreement does not approve implementation.

## S5 — see references/assessment.md

## S6 — Approval request template

```
Implementation approval request — <task-id>, plan vN
Scope: <what will be done>
Files: <exact paths> (nothing else will be modified)
Key risks: ...
Testing: ...
Assessment: NN.N% PASS, no critical misunderstandings
To approve, send exactly: APPROVE IMPLEMENTATION
(The gate hook, if active, unlocks on that same typed message.)
```

## S7 — Implementation
Follow SKILL.md section 5. Keep a running list of the files changed. If you deviate from the plan, stop and follow the deviation procedure in SKILL.md.

## S8 — Review template

```
Files created/modified: ...
Key changes and why each was needed: ...
Actual execution flow: ...
Differences from plan vN: none | ...
Security · performance · regressions · edge cases: ...
Tests added: ...
Tests executed: <command> → <result>   |   Not executed: <which, and why>
Known limitations / remaining risks: ...
Blind-spot sweep: <n findings> · resolved: ... · accepted by developer: ...
```

Then guide the developer through the important diff hunks with focused questions (references/review.md), and finish with the blind-spot sweep (references/review.md). If verification fails: investigate read-only. Any fix needs the relevant states again (S1, S3, S4, then S5 and S6).

## S9 — Consolidation
The developer explains: what changed, where, why, how the new code runs, how it solves the problem, the trade-offs, the remaining risks, how they would debug it, and how they would extend it. Assess with references/assessment.md, using the actual implementation instead of the plan.

## S10 — Learning summary template

```
Task <id> — complete
Problem solved: ...
Concepts learned: ...
Architecture understood: ...
Decisions made (and why): ...
Debugging techniques practised: ...
Knowledge gaps found → resolved: ...
Assistance levels needed: <concept: Lx, ...>
Assessment: pre NN.N% · post NN.N%
Accepted risks (from the sweep): none | ...
Further practice: ...
Approval revoked · Impl: LOCKED
```
