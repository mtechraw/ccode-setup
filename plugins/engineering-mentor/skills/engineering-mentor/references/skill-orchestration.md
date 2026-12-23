# Skill orchestration map

SKILL.md section 6 binds: this workflow overrides every skill here (precedence rule), missing skills fall back to inline instructions, and you never claim a skill ran unless you invoked it. Invoke the **first** skill listed for a state. Add the others only when their trigger applies. Low tier: only `superpowers:verification-before-completion`.

| State | Skill(s) | Role inside the mentor workflow |
|---|---|---|
| S0 Requirements | `agent-skills:interview-me` | One question at a time until intent, scope and acceptance criteria are clear |
| S0 (new feature, vague idea) | `agent-skills:spec-driven-development`, `agent-skills:idea-refine` | Structure requirements; the spec is shown in chat, not written to disk before S7 |
| S1/S2 (bugs, failures, unexpected behaviour) | `superpowers:systematic-debugging`, `agent-skills:debugging-and-error-recovery` | The method the developer follows; you coach, they investigate |
| S1/S2 (framework or library behaviour) | `agent-skills:source-driven-development` | Ground findings in the docs for the version in use |
| S1/S2 (performance) | `agent-skills:performance-optimization` | Measurement-first investigation |
| S3 Brainstorm | `superpowers:brainstorming` | Structured exploration of approaches and trade-offs |
| S3 (APIs, module boundaries) | `agent-skills:api-and-interface-design` | Contract and boundary trade-offs |
| S3 (UI work) | `agent-skills:frontend-ui-engineering` | Accessibility, state and component trade-offs |
| S3 (security-sensitive design) | `agent-skills:security-and-hardening` | Threats and safe defaults |
| S4 Plan | `superpowers:writing-plans`, `agent-skills:planning-and-task-breakdown` | Versioned plan with ordered, verifiable steps |
| S4 (High tier only) | `agent-skills:doubt-driven-development` | Adversarial review of the plan before agreement |
| S4 (architecture decisions) | `agent-skills:documentation-and-adrs` | Record decisions; ADR written only after S6, within scope |
| S5, S6, S9 | **none** | Assessment and approval are mentor-owned; never delegated |
| S7 Implement | `superpowers:test-driven-development`, `agent-skills:incremental-implementation` | Failing test first, then thin verifiable slices |
| S7 (isolation for risky work) | `superpowers:using-git-worktrees` | Only within approved scope |
| S7 (schema or API removal) | `agent-skills:deprecation-and-migration` | Expand/contract, safe migration |
| S8 Verify | `superpowers:verification-before-completion` (mandatory) | No success claim without executed evidence |
| S8 Review | `agent-skills:code-review-and-quality`, `superpowers:requesting-code-review` | Five-axis review the developer takes part in |
| S8 (security-sensitive) | `agent-skills:security-and-hardening` | Input, auth, data and dependency checks |
| S8 (simplification) | `agent-skills:code-simplification` | Surface unneeded complexity; fixes follow the deviation rule |
| S8 Blind-spot sweep (last step) | `code-review` (effort by tier, `--max-findings all`, never `--fix` or `--comment`), `agent-skills:doubt-driven-development`; `security-review` for High tier | Every grey area and black hole, small ones included |
| S10 (commit, PR, merge, separately authorised) | `agent-skills:git-workflow-and-versioning`, `superpowers:finishing-a-development-branch` | Clean commits and integration decision |
| Recovery after compaction | `agent-skills:context-engineering` | Decide what to restore |
| Hooks, permissions, settings | `update-config` | Propose exact settings and hook diffs (configuration task, not S0-S10) |
| Changing this skill | `anthropic-skills:skill-creator`, `superpowers:writing-skills` | Structure, frontmatter and evaluations (configuration task) |

## Precedence reminders
- Before S7: no file writes, commits, test creation or saved documents from any skill. Show the output in chat instead.
- Investigation skills never reveal the root cause before the developer has tried.
- `interview-me` in S0: skip its guess of the answer when the guess would name a likely cause. Ask about symptoms, expected behaviour and scope only.
- No skill output is assessment evidence, plan agreement or approval.
- Run skills without "auto" or skip-the-questions modes.
