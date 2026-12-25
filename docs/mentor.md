# Engineering mentor

`engineering-mentor` turns Claude into a mentor for one task. You investigate, reason and pass a short knowledge assessment first. Claude implements only after you approve the plan. The workflow has ten steps after setup (S0–S10) and works with any language or stack.

It never starts by itself. Type `/engineering-mentor` to start it for one task, and `/engineering-mentor off` to end it.

## What the plugin adds

- **The skill** with the S0–S10 workflow, risk tiers (Low, Standard, High), evidence labels and review questions.
- **Short global rules**, added to every Claude Code session. They only say when the mentor applies, so sessions that don't use it behave as usual.
- **A gate hook** (`hooks/mentor-gate.py`, needs `python3`) that enforces the lock, instead of relying on Claude to follow instructions.

## How the gate works

- It does nothing until you type `/engineering-mentor`. Other sessions are not affected.
- During a mentor task it blocks file edits, commands with side effects (installs, test runs, commits, `rm`, redirects) and all MCP calls until approval. Read-only commands such as `ls`, `cat`, `grep` and `git log` still work.
- Only a message you type on its own, `APPROVE IMPLEMENTATION`, unlocks it. `LOCK IMPLEMENTATION` locks it again. A new `/engineering-mentor` starts locked.
- Damaged or mismatched state stays locked. During a mentor task the gate also blocks changes to itself, its state, the skill, `~/.claude/settings*.json` and `~/.claude/CLAUDE.md`.

**Limits:** Shell filtering is a best-effort guard. Use a client sandbox for filesystem isolation. the gate can't check whether you really passed the assessment, or which files are in scope after approval; the skill handles those. Commands you run yourself with `!` aren't checked. Without `python3` the gate is off.

State is one small file per mentor session in `~/.claude/mentor-state/sessions/`. It is safe to delete.

## Read permission

The skill's reference files live in the plugin folder, outside your project. `install.sh` adds one read-only rule to `~/.claude/settings.json` so that Claude doesn't ask each time. If you installed the plugin by hand, add it yourself:

```json
{
  "permissions": {
    "allow": ["Read(~/.claude/plugins/cache/letscode-cli/engineering-mentor/**)"]
  }
}
```

If you already keep a copy of the mentor rules in `~/.claude/CLAUDE.md`, or your own copy of the gate hook, remove it. Otherwise both run twice.

For the Codex version, see [codex.md](codex.md).
