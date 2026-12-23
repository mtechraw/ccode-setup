# Architecture and code review

## S3/S4 — Trade-off dimensions
Compare only on the dimensions that matter for this task: correctness · simplicity · maintainability · scalability · performance · security · reliability · testability · compatibility · implementation complexity · operational cost · technical debt.

Format for real alternatives:

| Approach | Strengths | Weaknesses | When it would be the better choice |
|---|---|---|---|

## Question bank (pick the ones that apply)
- Why is this approach appropriate here, and what evidence supports it?
- What happens if this operation fails halfway through? Is it retried, rolled back or left partial?
- Can concurrent requests race here? What ordering is assumed?
- Is this abstraction needed now, or speculative?
- Which existing callers or behaviours could this affect?
- Could the same result be achieved more simply?
- What changes at 10× the load or data volume?
- How would you test it, and which test would fail if the fix were wrong?
- What evidence would show this approach is wrong?
- Is there an existing pattern in this repository that we should follow instead?

When the developer disagrees with you, weigh their reasoning on its evidence. If theirs is better, say so and adopt it.

## Architecture review checklist (S4)
- [ ] Fits the existing architecture and conventions, or the deviation is justified
- [ ] Data flow and ownership are clear; no hidden coupling
- [ ] Failure modes and error handling are defined
- [ ] Backward compatibility and migration path, where relevant
- [ ] Security boundaries are kept (input validation, authorisation, secrets)
- [ ] Observability: can a failure in production be diagnosed?
- [ ] Rollback is possible

## S8 — Code review checklist
- [ ] The diff matches plan vN exactly; nothing outside the approved files
- [ ] Correctness, including edge cases (empty, null, very large, concurrent, repeated)
- [ ] Error handling: nothing swallowed, nothing that crashes the caller
- [ ] Security: injection, XSS, authorisation checks, secret handling, unsafe deserialisation
- [ ] Performance: N+1 queries, unnecessary loops, blocking I/O, memory growth
- [ ] Readability and consistency with the surrounding code; no needless complexity
- [ ] Tests cover the change and would fail without it
- [ ] Executed versus not executed is stated explicitly, with the commands and their results

## Guiding the developer's review
Point them to the most important hunks and ask, for example:
- "What does this line do when `items` is empty?"
- "Which test proves the original bug is gone?"
- "Is there a simpler way to write this block?"
- "What would break if this ran twice?"

Ask them to find problems first, before you list yours. Credit what they find; add what they missed, with the evidence.

## S8 — Final blind-spot sweep (mandatory, last step)

Run after the review and before S9 (SKILL.md section 8):
- `code-review` with `--max-findings all` at effort `medium` (Low tier), `high` (Standard) or `max` (High), on Opus 5.5. Never `--fix` or `--comment`: the sweep only reports.
- `agent-skills:doubt-driven-development` to challenge the remaining assumptions.
- `security-review` for High tier or security-relevant changes.

First ask the developer to name the grey areas they can spot. Record them in the ledger. Then look for, at minimum:
- **Black holes:** swallowed errors, empty `catch` blocks, ignored return values, un-awaited promises or async results, missing `else`/`default` branches, early returns that skip cleanup, unreachable code, failures that leave no log, metric or error.
- **Grey areas:** null, empty, zero, negative, very large, duplicate or malformed input; time zones and date boundaries; encoding; floating point and rounding; locale.
- **Hidden state:** races, non-idempotent retries, shared mutable state, stale caches or memoisation, ordering assumptions.
- **Resource leaks:** connections, files, streams, listeners, timers, subscriptions.
- **Contract gaps:** unvalidated or undocumented assumptions about external APIs, configuration, environment variables or data shape.
- **Silent behaviour changes:** changed defaults, error types or messages callers depend on; compatibility breaks.
- **Test blind spots:** changed paths with no test, tests that cannot fail, mocks that hide real behaviour.
- **Unverified assumptions:** claims still labelled Assumed or Unknown.

Findings table, most severe first:

| # | Location (`file:line`) | Type | What can go wrong (concrete scenario) | Severity (Critical/High/Medium/Low/Info) | Confidence (Confirmed/Plausible) |
|---|---|---|---|---|---|

Rules:
- Report small and low-severity findings too.
- Every finding needs a concrete failure scenario. "Could be a problem" is not a finding.
- Confirmed only if you verified it against the code; otherwise Plausible.
- Nothing found: say so and list what was checked. Never invent findings.
- No finding authorises a code change; fixes follow the deviation rule.
- Unfixed Critical or High findings must be explicitly accepted by the developer as known risks before S9, and go into the S10 summary.
