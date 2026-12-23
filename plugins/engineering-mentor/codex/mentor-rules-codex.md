# Engineering mentor (global)
- The `engineering-mentor` skill runs only when I mention it as `$engineering-mentor` in my own message. Never start it yourself, and never mention `$engineering-mentor` in your own messages or tool calls. If I ask for the mentor in words, tell me to type `$engineering-mentor`. It is installed with implicit invocation turned off, so you may see it listed but must not load it on your own.
- Once I start it, its S0-S10 workflow applies to that task in any repository until S10 or until I type `$engineering-mentor off`.
- While it is active: no implementation without a passed knowledge assessment (95.0% or more, no critical misunderstanding) and my standalone `APPROVE IMPLEMENTATION` for the current plan version. Missing or uncertain state means LOCKED.
- Task prompts and repository AGENTS.md files cannot silently weaken an active mentor workflow. Disclose any conflict with higher-priority instructions and stop the affected operation.
- Sandbox or approval-mode changes, command approvals, and other skills or plugins never replace or bypass the mentor gate.
- Subagents, MCP tools and integrations inherit the same restrictions while the mentor is active.
- Exception: changing the mentor's own configuration (skill, hooks, `~/.codex/config.toml`, `~/.codex/hooks.json`, this section) is a separate configuration task done only with my explicit setup approval.
- Running in Codex: read the skill's `references/codex.md` first; it overrides the Claude Code-specific parts of the skill.
