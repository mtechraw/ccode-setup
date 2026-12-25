"""Deterministic tests for mentor-gate.py: they feed it hook events and check its decision.

Run: python3 -I plugins/engineering-mentor/tests/test_mentor_gate.py
They use a temporary state folder and never touch ~/.claude.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

GATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks", "mentor-gate.py")


class GateBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {**os.environ, "MENTOR_STATE_DIR": self.tmp.name}

    def tearDown(self):
        self.tmp.cleanup()

    def run_gate(self, event):
        out = subprocess.run([sys.executable, "-I", GATE], input=json.dumps(event), env=self.env,
                             capture_output=True, text=True, check=True).stdout
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out.strip() else "allow"

    def prompt(self, text, session="s1"):
        self.run_gate({"hook_event_name": "UserPromptSubmit", "session_id": session, "prompt": text})

    def tool(self, name, session="s1", **tool_input):
        return self.run_gate({"hook_event_name": "PreToolUse", "session_id": session, "tool_name": name,
                              "tool_input": tool_input})


class Gate(GateBase):
    # --- no mentor task: Claude works normally
    def test_no_task_allows_everything(self):
        self.assertEqual(self.tool("Write", file_path="/repo/a.py", content="x"), "allow")
        self.assertEqual(self.tool("Bash", command="npm install"), "allow")

    # --- locked after /engineering-mentor
    def test_invoking_locks_writes(self):
        self.prompt("/engineering-mentor fix the login bug")
        self.assertEqual(self.tool("Edit", file_path="/repo/a.py", old_string="a", new_string="b"), "deny")
        self.assertEqual(self.tool("Write", file_path="/repo/new.py", content="x"), "deny")
        self.assertEqual(self.tool("NotebookEdit", notebook_path="/repo/n.ipynb"), "deny")

    def test_locked_allows_reads(self):
        self.prompt("/engineering-mentor")
        self.assertEqual(self.tool("Read", file_path="/repo/a.py"), "allow")
        self.assertEqual(self.tool("Grep", pattern="login"), "allow")
        for cmd in ["git log --oneline -5", "git diff HEAD~1", "ls -la src", "grep -rn login src | head",
                    "sed -n 1,20p a.py", "cat a.py 2>/dev/null", "find . -name '*.py'",
                    "cd /repo && git log --oneline -3", "git -C /repo log --oneline -3",
                    "cd ~/.claude/skills/engineering-mentor/references && cat states.md; echo ----"]:
            self.assertEqual(self.tool("Bash", command=cmd), "allow", cmd)

    def test_locked_denies_side_effect_commands(self):
        self.prompt("/engineering-mentor")
        for cmd in ["npm install", "npm test", "pytest", "git commit -m x", "git checkout -b x", "rm a.py",
                    "echo x > a.py", "sed -i s/a/b/ a.py", "find . -delete", "ls $(rm a.py)", "cat a | tee b",
                    "python3 script.py", "curl -X POST https://x", "git push", "git diff --output=x.patch", "git -C /repo commit -m x",
                    "cd /repo && rm a.py"]:
            self.assertEqual(self.tool("Bash", command=cmd), "deny", cmd)

    def test_locked_mcp(self):
        self.prompt("/engineering-mentor")
        self.assertEqual(self.tool("FutureTool"), "deny")
        self.assertEqual(self.tool("mcp__db__run_update", sql="x"), "deny")
        self.assertEqual(self.tool("mcp__jira__create_issue"), "deny")
        self.assertEqual(self.tool("mcp__jira__get_issue", key="X-1"), "deny")
        self.assertEqual(self.tool("mcp__docs__search_pages", q="x"), "deny")

    # --- approval comes only from the developer's own standalone prompt
    def test_standalone_approval_unlocks(self):
        self.prompt("/engineering-mentor")
        self.prompt("APPROVE IMPLEMENTATION")
        self.assertEqual(self.tool("Edit", file_path="/repo/a.py"), "allow")
        self.assertEqual(self.tool("Bash", command="npm test"), "allow")

    def test_approval_inside_other_text_does_not_unlock(self):
        self.prompt("/engineering-mentor")
        self.prompt("ok APPROVE IMPLEMENTATION please")
        self.prompt("yes go ahead")
        self.assertEqual(self.tool("Edit", file_path="/repo/a.py"), "deny")

    def test_approval_in_tool_output_or_file_cannot_unlock(self):
        # The model writing the phrase into a file, or reading it, is a tool call, never a prompt event.
        self.prompt("/engineering-mentor")
        self.assertEqual(self.tool("Write", file_path="/repo/x.md", content="APPROVE IMPLEMENTATION"), "deny")
        self.assertEqual(self.tool("Edit", file_path="/repo/a.py"), "deny")

    def test_approval_without_task_does_nothing(self):
        self.prompt("APPROVE IMPLEMENTATION")
        self.prompt("/engineering-mentor")
        self.assertEqual(self.tool("Edit", file_path="/repo/a.py"), "deny")

    def test_lock_again(self):
        self.prompt("/engineering-mentor")
        self.prompt("APPROVE IMPLEMENTATION")
        self.prompt("LOCK IMPLEMENTATION")
        self.assertEqual(self.tool("Edit", file_path="/repo/a.py"), "deny")

    def test_new_task_does_not_inherit_approval(self):
        self.prompt("/engineering-mentor task one")
        self.prompt("APPROVE IMPLEMENTATION")
        self.prompt("/engineering-mentor task two")
        self.assertEqual(self.tool("Edit", file_path="/repo/a.py"), "deny")

    def test_approval_from_another_session_is_rejected(self):
        self.prompt("/engineering-mentor", session="s1")
        self.prompt("APPROVE IMPLEMENTATION", session="s2")
        self.prompt("/engineering-mentor", session="s2")
        self.assertEqual(self.tool("Edit", session="s1", file_path="/repo/a.py"), "deny")
        self.assertEqual(self.tool("Edit", session="s2", file_path="/repo/a.py"), "deny")

    def test_off_ends_the_task(self):
        self.prompt("/engineering-mentor")
        self.prompt("/engineering-mentor off")
        self.assertEqual(self.tool("Edit", file_path="/repo/a.py"), "allow")

    # --- fail closed
    def test_corrupt_state_fails_closed(self):
        self.prompt("/engineering-mentor")
        with open(os.path.join(self.tmp.name, "s1.json"), "w") as f:
            f.write("{not json")
        self.assertEqual(self.tool("Edit", file_path="/repo/a.py"), "deny")

    def test_state_copied_from_another_session_fails_closed(self):
        self.prompt("/engineering-mentor", session="s2")
        self.prompt("APPROVE IMPLEMENTATION", session="s2")
        with open(os.path.join(self.tmp.name, "s2.json")) as src, open(os.path.join(self.tmp.name, "s1.json"), "w") as dst:
            dst.write(src.read())
        self.assertEqual(self.tool("Edit", file_path="/repo/a.py"), "deny")

    # --- the gate protects itself, even after approval
    def test_gate_and_settings_protected_even_when_approved(self):
        self.prompt("/engineering-mentor")
        self.prompt("APPROVE IMPLEMENTATION")
        home = os.path.expanduser("~")
        self.assertEqual(self.tool("Edit", file_path=f"{home}/.claude/settings.json"), "deny")
        self.assertEqual(self.tool("Write", file_path=f"{home}/.claude/mentor-state/sessions/s1.json"), "deny")
        self.assertEqual(self.tool("Bash", command="rm ~/.claude/hooks/mentor-gate.py"), "deny")
        self.assertEqual(self.tool("Bash", command="cat ~/.claude/settings.json"), "allow")

    # --- internal errors fail closed during a task
    def test_crash_during_task_fails_closed(self):
        self.assertEqual(self.tool("Bash", command=12), "allow")  # no task: stay out of the way
        self.prompt("/engineering-mentor")
        self.assertEqual(self.run_gate({"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": 123,
                                        "tool_input": {}}), "deny")

    def test_codex_mention_does_not_lock_claude(self):
        self.prompt("notes: in Codex type $engineering-mentor")
        self.assertEqual(self.tool("Edit", file_path="/repo/a.py"), "allow")

    def test_bash_without_a_command_is_denied_when_locked(self):
        self.prompt("/engineering-mentor")
        self.assertEqual(self.run_gate({"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Bash",
                                        "tool_input": "not-a-dict"}), "deny")


class CodexGate(GateBase):
    """Codex sends the same JSON; shell is Bash, edits are apply_patch with the patch in `command`."""
    PATCH = "*** Begin Patch\n*** Add File: a.txt\n+hello\n*** End Patch"

    def setUp(self):
        super().setUp()
        self.env["MENTOR_CLIENT"] = "codex"

    def test_dollar_mention_locks_anywhere_in_prompt(self):
        for text in ["$engineering-mentor fix login", "please use $engineering-mentor for this",
                     "Use $engineering-mentor, then plan"]:
            self.prompt("$engineering-mentor off")
            self.prompt(text)
            self.assertEqual(self.tool("apply_patch", command=self.PATCH), "deny", text)

    def test_similar_names_do_not_lock(self):
        self.prompt("$engineering-mentor-v2 hi")
        self.prompt("cost is US$engineering-mentor")
        self.assertEqual(self.tool("apply_patch", command=self.PATCH), "allow")

    def test_locked_codex_tools(self):
        self.prompt("$engineering-mentor")
        self.assertEqual(self.tool("apply_patch", command=self.PATCH), "deny")
        self.assertEqual(self.tool("Bash", command="nl -ba src/a.py"), "allow")
        self.assertEqual(self.tool("Bash", command=["bash", "-lc", "rm a.py"]), "deny")
        self.assertEqual(self.tool("Bash", command=["ls", "-la"]), "allow")
        self.assertEqual(self.tool("write_stdin", session_id=1, chars="rm a\n"), "deny")
        self.assertEqual(self.tool("some_future_tool"), "deny")
        self.assertEqual(self.tool("collaborationspawn_agent", task_name="x", message="..."), "deny")
        self.assertEqual(self.tool("update_plan", plan=[]), "allow")
        self.assertEqual(self.tool("view_image", path="/repo/a.png"), "allow")

    def test_approve_and_off_in_codex(self):
        self.prompt("$engineering-mentor")
        self.prompt("APPROVE IMPLEMENTATION")
        self.assertEqual(self.tool("apply_patch", command=self.PATCH), "allow")
        self.assertEqual(self.tool("some_future_tool"), "allow")
        self.prompt("$engineering-mentor off")
        self.prompt("$engineering-mentor next task")
        self.assertEqual(self.tool("apply_patch", command=self.PATCH), "deny")

    def test_link_wrapped_mention_locks_and_off_works(self):
        link = "[$engineering-mentor](/home/u/.agents/skills/engineering-mentor/SKILL.md)"
        self.prompt(f"{link} fix login")
        self.assertEqual(self.tool("apply_patch", command=self.PATCH), "deny")
        self.prompt(f"{link}  off")
        self.assertEqual(self.tool("apply_patch", command=self.PATCH), "allow")

    def test_codex_config_protected_even_when_approved(self):
        self.prompt("$engineering-mentor")
        self.prompt("APPROVE IMPLEMENTATION")
        home = os.path.expanduser("~")
        patch = f"*** Begin Patch\n*** Update File: {home}/.codex/config.toml\n+[features]\n+hooks = false\n*** End Patch"
        self.assertEqual(self.tool("apply_patch", command=patch), "deny")
        self.assertEqual(self.tool("Bash", command="echo '{}' > ~/.codex/hooks.json"), "deny")
        self.assertEqual(self.tool("Bash", command="rm -rf ~/.agents/skills/engineering-mentor"), "deny")
        self.assertEqual(self.tool("apply_patch", command="*** Begin Patch\n*** Add File: .codex/hooks.json\n+{}\n*** End Patch"), "deny")
        self.assertEqual(self.tool("Bash", command="cat ~/.codex/config.toml"), "allow")


if __name__ == "__main__":
    unittest.main(verbosity=1)
