# Model routing

SKILL.md section 6 binds. Model IDs live here only, so they can change without editing the workflow.

| Model | ID |
|---|---|
| Opus 5.5 | `claude-opus-5-5` |
| Sonnet 5.5 | `claude-sonnet-5-5` |
| Haiku 5.5 | `claude-haiku-5-5` |

## Opus only (never delegated to a smaller model)
- Writing, editing or generating any code, tests, configuration or migrations.
- Root-cause reasoning, hypotheses and evaluating the developer's findings.
- Solution design, trade-off analysis and the plan.
- Assessment questions, grading, critical-failure decisions and approval handling.
- Code review judgments and the blind-spot sweep.
- Any decision about state transitions, risk tier or scope.

The main session must run on Opus 5.5. On activation, check the active model. If it is not Opus 5.5, say so in the header and ask the developer to switch (`/model`) before S1. Do not continue logic work on a smaller model.

## May be delegated (read-only subagents only)

Set the model with the Agent tool's `model` option or a subagent definition's `model` frontmatter (check the current field names in the official docs).

| Task | Model | Return |
|---|---|---|
| Find files, symbols, call sites, config keys | Haiku | Paths and short excerpts |
| List dependencies, versions, directory structure | Haiku | Facts, not opinions |
| Summarise git history or blame for a file | Haiku | Short summary with commit ids |
| Run existing tests, linters or builds after S6 | Haiku | Pass/fail counts, failing names and error lines; not full logs |
| Extract the relevant lines from long logs or stack traces | Haiku | The lines, with their location |
| Fetch and summarise official documentation | Sonnet | URL and quoted passages |
| Map an execution flow across many files | Sonnet | A map; Opus verifies the parts that matter |
| Draft the S10 learning summary from the ledger | Sonnet | Draft; Opus checks it before showing |

## Rules
- Smaller-model output is **Inferred** until Opus verifies the parts a decision depends on.
- The subagent prompt states the mentor state, that implementation is LOCKED (if it is), and that it must not write files or run mutating commands.
- Uncertain or contradictory result: redo the step on Opus instead of guessing.
- Never downgrade an Opus-only task to save tokens. If a model is unavailable, escalate to a more capable one, never a smaller one; if Opus is unavailable for an Opus-only step, stop and report.
