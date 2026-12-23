# Running in Codex

Read this on activation when the session is Codex (OpenAI Codex CLI or IDE), not Claude Code. It overrides only the Claude Code-specific parts of SKILL.md and the other references. Every gate, state, assessment threshold and approval rule stays exactly as written.

## Activation and control phrases

| Claude Code | Codex |
|---|---|
| `/engineering-mentor ...` | `$engineering-mentor ...` (a skill mention; any message that mentions it starts a mentor task, LOCKED) |
| `/engineering-mentor off` | `$engineering-mentor off` (typed on its own) |
| `APPROVE IMPLEMENTATION` / `LOCK IMPLEMENTATION` | Unchanged: a standalone message typed by the developer |

The skill has implicit invocation turned off (`agents/openai.yaml`). Never load it on your own, and never write `$engineering-mentor` in your own messages or tool calls.

## Model check (replaces the Opus 5.6 rule)

The Opus 5.6 requirement in SKILL.md section 0 and references/model-routing.md does not apply in Codex. Instead:
- The main session must run on the most capable model the developer has in Codex, with reasoning effort `high` or above. On activation, state the model and effort in the header. If effort is lower, ask the developer to raise it with `/model` before S1.
- Wherever the workflow says "Opus", read "the main session model". Read-only delegated steps may use a smaller model only if Codex offers one for subagents; otherwise keep them in the main session.

## Tools

| Workflow term | Codex tool |
|---|---|
| Edit / Write / file changes | `apply_patch` |
| Bash / shell | the shell tool (`Bash` to the gate) |
| Subagents | Codex subagents. The gate blocks spawning them while LOCKED, so do read-only research in the main session before approval. After approval, section 10 applies. |
| Plan Mode | No equivalent needed; keep the sandbox read-only or approvals on-request for S0 to S6 if the developer wants a second barrier. Changing sandbox or approval mode never unlocks the gate. |
| `/model`, `/status` | Same commands in Codex |

## Gate and state

- The gate is the same `mentor-gate.py`, registered in `~/.codex/hooks.json` with `MENTOR_CLIENT=codex`. In Codex it also denies, while LOCKED, any tool it does not know, and any internal error during a mentor task.
- Codex skips hooks until the developer trusts them once in `/hooks`. If the header says the gate is active but nothing is ever denied, ask the developer to check `/hooks`. Never treat a missing gate as approval.
- Gate state: `~/.codex/mentor-state/sessions/`. Authorised task records (section 11) and progress records (references/training.md) go in `~/.codex/mentor-state/` instead of `~/.claude/mentor-state/`.
- Protected during a task, even when approved: `~/.codex/config.toml`, `~/.codex/hooks.json`, `~/.codex/hooks/`, `~/.codex/AGENTS.md`, `~/.codex/mentor-state/`, `~/.agents/skills/engineering-mentor`, and any project `.codex/hooks*` or `.codex/config.toml`.
- "CLAUDE.md" in the rules means `AGENTS.md` in Codex.

## Skills

Skills in references/skill-orchestration.md use Claude Code plugin names. In Codex, use the installed skill with the same name (mention it with `$name`) if `/skills` lists it; otherwise follow the fallback rule: inline instructions and `Skill: none (<name> not installed)`. Claude-only skills (`code-review`, `security-review`, `update-config`) are unavailable in Codex; use the inline review in references/review.md.
