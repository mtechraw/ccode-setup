"""Integration checks with disposable repositories and terminal panes."""

import fcntl
import json
import os
import pty
import select
import struct
import subprocess
import sys
import tempfile
import termios
import time
import unittest
from pathlib import Path
from unittest.mock import patch

EXTRAS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXTRAS))
import board
import terminal_view as view
from codex_router import helper_args
from team import records


class Team(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.root = self.home / "repo one"
        self.root.mkdir()
        self.git("init", "-q")
        (self.root / "sample").write_text("before\n")
        (self.root / ".gitignore").write_text("cache\n")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "base")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

    def team(self, *args, cwd=None, fail=False):
        result = subprocess.run(
            [EXTRAS / "letscode", "team", *args],
            cwd=cwd or self.root,
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(bool(result.returncode), fail, result.stderr)
        return result.stdout + result.stderr

    def start(self):
        self.team("start", "parser", "Handle whitespace", "--scope", "sample", "--check", "unit")
        return Path(records(self.root)[0]["tree"])

    def test_open_runs_each_client_in_the_task_worktree(self):
        tree = self.start()
        for client in ("codex", "claude"):
            stub = self.home / client
            stub.write_text("#!/bin/sh\npwd\n")
            stub.chmod(0o700)
            with patch.dict(os.environ, PATH=f"{self.home}:{os.environ['PATH']}"):
                self.assertEqual(self.team("open", "parser", client).strip(), str(tree))

    def test_isolation_and_shared_notes(self):
        tree = self.start()
        self.assertNotEqual(tree, self.root)
        (tree / "sample").write_text("after\n")
        self.assertIn(("+after", "good"), board.changes(tree))
        self.assertIn(("-before", "bad"), board.changes(tree))
        self.assertEqual((self.root / "sample").read_text(), "before\n")
        self.team("note", "parser", "tests ran", cwd=tree)
        self.team("update", "parser", "review", "ready")
        self.assertIn("tests ran", self.team("show", "parser"))
        self.assertIn("tests ran", str(records(self.root, history=True)))
        self.assertIn("review", self.team("list", cwd=tree))
        self.assertIn("completed", self.team("clean", "parser", fail=True))
        self.team("update", "parser", "completed", "reviewed")
        self.assertIn("changes", self.team("clean", "parser", fail=True))
        self.assertTrue(tree.exists())

    def test_retire_checks_ignored_files_and_keeps_branch(self):
        tree = self.start()
        self.team("update", "parser", "completed", "done")
        (tree / "cache").touch()
        self.team("clean", "parser", fail=True)
        self.assertTrue(tree.exists())
        (tree / "cache").unlink()
        self.team("clean", "parser")
        self.assertFalse(tree.exists())
        self.assertIn("letscode/parser", self.git("branch", "--list"))
        self.assertIn("retired", self.team("show", "parser"))

    def test_invalid_names_and_duplicates(self):
        self.team("show", "../escape", fail=True)
        self.start()
        self.team("start", "parser", "again", "--scope", "a", "--check", "b", fail=True)
        self.assertEqual(len(records(self.root)), 1)

    def test_display(self):
        data = {
            "context": {"tokens": 100, "window": 500},
            "limits": [{"kind": "seven_day", "percentUsed": 42, "resetsAt": time.time() + 3600}],
            "agents": [{"model": "m", "isWorking": True, "startedAt": 1000, "tokens": 1250}],
        }
        rows = list(board.meters(data)) + list(board.agents(data, 500, 60))
        for word in ("400 tokens remaining", "7d", "42%", "No reported activity", "1,250"):
            self.assertIn(word, str(rows))

    def test_claude_usage_before_and_after_first_turn(self):
        state = {"context": {"window": 1_000_000}, "limits": [], "tokens": {}}
        initial = str(list(board.meters(state)))
        self.assertIn("1,000,000 tokens", initial)
        self.assertIn("Waiting for Claude", initial)
        self.assertNotIn("remaining", initial)
        state["context"]["tokens"] = 100
        state["tokens"] = {"claude-sonnet": 1200, "claude-opus": 3400}
        reported = str(list(board.meters(state)))
        self.assertIn("999,900 tokens remaining", reported)
        self.assertIn("Session tokens · 4,600", reported)
        self.assertIn("claude-opus  3,400", reported)
        self.assertIn("claude-sonnet  1,200", reported)
        self.assertNotIn("Waiting", reported)

    def test_codex_roles_and_limits(self):
        with patch.dict(os.environ, LETSCODE_MAX_AGENTS="5"):
            self.assertIn("agents.max_concurrent_threads_per_session=5", helper_args(self.home))
        for role in ("explorer", "researcher", "reviewer", "sweep"):
            self.assertIn('sandbox_mode = "read-only"', (self.home / (role + ".toml")).read_text())

    def test_summary_has_aligned_columns_and_a_narrow_stack(self):
        tree = self.start()
        self.team("update", "parser", "review", "Check spaces", cwd=tree)
        data = {"agents": [{"model": "Sol", "label": "修正 " * 22, "isWorking": True}]}
        for width in (34, 81, 82, 110):
            rows = view.summary([(str(self.root), records(self.root))], data, width, time.time(), 600)
            lines = ["".join(text for text, _ in row) for row in rows]
            self.assertTrue(all(view.cells(line) <= width for line in lines))
            self.assertIn("Running (1)", lines[0])
            self.assertIn("Review & results (1)", " ".join(lines))
            self.assertEqual(lines[0].count("│"), 2 if width >= 82 else 0)

    def test_diff_gutters_bands_wrapping_and_escape_sequences(self):
        diff = [
            ("@@ -12,2 +12,2 @@", "title"),
            ("-return old", "bad"),
            ("+return 24", "good"),
            (" end", "plain"),
        ]
        rows = list(view.diff_rows(diff, 36))
        self.assertEqual([row[0][0].strip() for row in rows], ["12 -", "12 +", "13"])
        self.assertIn(("return", "addkey"), rows[1])
        for row in rows:
            self.assertEqual(sum(view.cells(text) for text, _ in row), 36)
        narrow = list(view.diff_rows([diff[0], ("+修正修正", "good")], 3))
        self.assertEqual(len(narrow), 4)
        self.assertNotIn("\x1b]0;", view.ansi([("bad\x1b]0;title\x07", "plain")]))

    def test_long_diff_heading_fits_model_pane(self):
        diff = [("@@ -1 +1 @@", "title"), ("@@ -10 +10 @@ " + "修正" * 25, "title")]
        [heading] = view.diff_rows(diff, 50, wrap=False)
        self.assertLessEqual(view.cells(heading[0][0]), 50)
        self.assertTrue(heading[0][0].endswith("…"))

    def test_preview_can_be_disabled(self):
        with patch.dict(os.environ, LETSCODE_NO_PREVIEW="1"), patch.object(board, "changes") as read:
            self.assertEqual(board.Preview().rows(self.root, 55, 10), [])
            read.assert_not_called()
            self.assertFalse(board.show_diff(0, False))
            self.assertTrue(board.show_diff(1, False))
        with patch.dict(os.environ, LETSCODE_PRIVACY="1"):
            self.assertFalse(board.show_diff(1, False))

    def test_terminal(self):
        self.start()
        state = self.home / ".local/state/letscode-cli"
        state.mkdir(parents=True)
        (state / "letscode-cli-1-2.json").write_text(json.dumps({"version": 1, "cwd": str(self.root)}))
        for args, first in [
            (["letscode", "activity"], b""),
            (["letscode-cli-models", "letscode-cli-1-2", str(os.getpid())], b"a"),
            (["letscode-hud", str(os.getpid())], b"a"),
        ]:
            with self.subTest(script=args[0]):
                master, slave = pty.openpty()
                fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 22, 55, 0, 0))
                proc = subprocess.Popen(
                    [EXTRAS / args[0], *args[1:]],
                    cwd=self.root,
                    stdin=slave,
                    stdout=slave,
                    stderr=slave,
                    env={**os.environ, "HOME": str(self.home), "TERM": "xterm-256color"},
                )
                try:
                    if first:
                        self.assertTrue(select.select([master], [], [], 4)[0])
                    for key, target in [(first, b"Tasks"), (b"2", b"repository"), (b"5", b"Colour")]:
                        os.write(master, key)
                        out = b""
                        end = time.time() + 4
                        while time.time() < end and target not in out:
                            if select.select([master], [], [], 0.1)[0]:
                                out += os.read(master, 65536)
                        self.assertIn(target, out)
                    os.write(master, b"q")
                    if not first:
                        # Drain the final redraw so curses can finish on a small macOS PTY.
                        end = time.monotonic() + 3
                        while proc.poll() is None and time.monotonic() < end:
                            if select.select([master], [], [], 0.1)[0]:
                                os.read(master, 65536)
                        self.assertEqual(proc.wait(3), 0)
                finally:
                    os.close(master)
                    os.close(slave)
                    if proc.poll() is None:
                        proc.kill()
                    proc.wait(3)


if __name__ == "__main__":
    unittest.main()
