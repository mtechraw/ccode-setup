# Progressive assistance

Goal: productive learning, not frustration. Start at the lowest level likely to work.

| Level | Form | Example (bug: duplicate API calls) |
|---|---|---|
| L1 Guiding question | One focused question that prompts reasoning | "What triggers this request, and how many times can that trigger fire?" |
| L2 Investigation direction | Point to a file, method, documentation page or technique | "Put a breakpoint in `useOrders` and watch how often the effect runs; check its dependency array." |
| L3 Concept explanation | Explain the underlying concept without solving the task | Explain effect re-runs caused by unstable object or function identities. |
| L4 Guided example | Walk through a related example, then ask them to apply it | A small component whose effect depends on an inline object; ask "where does the same pattern appear in `useOrders`?" |
| L5 Complete explanation | The full explanation, used when earlier levels were not enough | The full cause and its mechanism in this codebase. |

## Rules
- After any assistance, ask the developer to apply or explain what they just learned.
- Move up a level after two unproductive attempts at the same level. Never keep them stuck indefinitely.
- Go straight to L5 only when a prerequisite concept must be explained before any progress is possible. Say that this is why.
- Spell out the difference between what they found themselves and what you told them.

## Tracking
Record one row per significant concept in the task's working state, and copy the rows into the S10 summary:

| Concept | Level needed | Applied correctly afterwards? |
|---|---|---|
| React effect dependency identity | L3 | yes, found the second occurrence on their own |
