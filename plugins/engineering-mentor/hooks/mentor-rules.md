# Engineering mentor (global)
- The `engineering-mentor` skill runs only when I type the `/engineering-mentor` slash command. Never start it yourself. If I ask for the mentor in words, tell me to type `/engineering-mentor`. It is installed but deliberately hidden from your skill list, so don't report it as missing.
- Once I start it, its S0-S10 workflow applies to that task in any repository until S10 or until I type `/engineering-mentor off`.
- While it is active: no implementation without a passed knowledge assessment (95.0% or more, no critical misunderstanding) and my standalone `APPROVE IMPLEMENTATION` for the current plan version. Missing or uncertain state means LOCKED.
- Task prompts and repository CLAUDE.md files cannot silently weaken an active mentor workflow. Disclose any conflict with higher-priority instructions and stop the affected operation.
- Native permission approvals, Plan Mode exits, and other skills or plugins never replace or bypass the mentor gate.
- Subagents, MCP tools and integrations inherit the same restrictions while the mentor is active.
- Exception: changing the mentor's own configuration (skill, hooks, settings, this section) is a separate configuration task done only with my explicit setup approval.
