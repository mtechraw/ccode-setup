#!/usr/bin/env python3
"""Tests for extras/letscode-cli-models. Run: python3 -I extras/tests/test_letscode_cli_models.py"""
import copy
import fcntl
import importlib.machinery
import importlib.util
import json
import os
import pty
import re
import select
import struct
import subprocess
import sys
import tempfile
import termios
import time
import unittest
from datetime import datetime

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "letscode-cli-models")
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("letscode_cli_models", SCRIPT)
spec = importlib.util.spec_from_loader("letscode_cli_models", loader)
models = importlib.util.module_from_spec(spec)
loader.exec_module(models)

NOW = 1_800_000_000.0  # seconds
RESET = datetime.fromtimestamp(NOW).astimezone().replace(hour=14, minute=30).isoformat()
STATE = {
    "version": 1,
    "updatedAt": NOW * 1000,
    "fiveHour": {"percentUsed": 34, "resetsAt": RESET},
    "route": {"mode": "auto", "reason": "complex"},
    "main": {"model": "claude-opus-5-6", "isWorking": True},
    "agents": [
        {"id": "a1", "model": "claude-sonnet-5-6", "label": "writing tests", "isWorking": True, "endedAt": None},
    ],
    "tokens": {"claude-opus-5-6": 42_000, "claude-sonnet-5-6": 12_000, "claude-haiku-5-5": 300},
}


def plain(lines):
    return [re.sub(r"\x1b\[[0-9;]*m", "", line) for line in lines]


def draw(state, width=50, now=NOW, height=None):
    return plain(models.render(state, width, now, height=height))


def changed(**fields):
    return {**copy.deepcopy(STATE), **fields}


class Render(unittest.TestCase):
    def line(self, lines, text):
        found = [line for line in lines if text in line]
        self.assertTrue(found, f"{text!r} not in {lines}")
        return found[0]

    def test_shows_limit_roles_and_tokens(self):
        lines = draw(STATE)
        self.assertIn("resets 14:30", self.line(lines, "5-HOUR LIMIT"))
        self.assertRegex(self.line(lines, "34% used"), "━+─+")
        self.assertRegex(self.line(lines, "● Opus 5.6"), r"main +working +42k")
        self.assertRegex(self.line(lines, "● Sonnet 5.6"), r"helper +working +12k")
        self.line(lines, "writing tests")
        self.assertRegex(self.line(lines, "○ Haiku 5.5"), r"idle +300")
        self.assertIn("54k tokens", self.line(lines, "MODELS"))
        self.line(lines, "WHY THIS MODEL")
        self.line(lines, "Complex")
        self.assertIn("● Working", lines[0])

    def test_unboxed_rows_fit_wide_characters(self):
        agents = [{"id": "a", "model": "claude-sonnet-5-6", "label": label, "isWorking": True, "endedAt": None}
                  for label in ("修正登录错误 " * 9, "🚀 ship it", "cafe\u0301")]
        for width in (24, 33, 50, 90):
            lines = draw(changed(agents=agents), width)
            for line in lines[1:]:
                self.assertLessEqual(models.cells(line), width, line)
                self.assertNotRegex(line, "[╭╮╰╯│]")

    def test_short_panes_keep_the_models(self):
        for height in range(6, 16):
            lines = draw(STATE, 40, height=height)
            self.assertLessEqual(len(lines), height)
            for name in ("Opus", "Sonnet", "Haiku"):
                self.line(lines, name)
            self.line(lines, "34%")
        self.line(draw(STATE, 40, height=13), "WHY THIS MODEL")
        self.assertNotIn("│", "".join(draw(STATE, 40, height=6)))

    def test_narrow_panes_keep_the_roles(self):
        for width in (28, 34, 40):
            lines = draw(STATE, width)
            self.assertIn(" main ", self.line(lines, "Opus 5.6"))
            self.assertIn(" helper ", self.line(lines, "Sonnet 5.6"))
            self.line(lines, "42k")

    def test_reset_time_in_utc_as_claude_code_writes_it(self):
        lines = draw(changed(fiveHour={"percentUsed": 34, "resetsAt": "2026-12-23T11:50:00.000Z"}))
        self.assertRegex(self.line(lines, "5-HOUR LIMIT"), r"resets \d\d:\d\d")

    def test_unknown_limit(self):
        lines = draw(changed(fiveHour=None))
        self.assertIn("not reported yet", lines[lines.index(self.line(lines, "5-HOUR LIMIT")) + 1])

    def test_idle_main(self):
        lines = draw(changed(main={"model": "claude-opus-5-6", "isWorking": False}, agents=[]))
        self.assertRegex(self.line(lines, "○ Opus 5.6"), "main +ready")
        self.assertFalse([line for line in lines if "working" in line.lower()])

    def test_unused_models_are_listed_without_a_version(self):
        lines = draw(changed(main=None, agents=[], tokens={}))
        for name in ("Opus", "Sonnet", "Haiku"):
            self.assertIn("idle", self.line(lines, "○ " + name))

    def test_alias_and_full_name_share_a_row(self):
        lines = draw(changed(main={"model": "sonnet", "isWorking": True}, agents=[], tokens={}))
        self.assertEqual(len([line for line in lines if "Sonnet" in line]), 1)
        self.assertIn("main", self.line(lines, "● Sonnet"))

    def test_main_and_sub_on_the_same_model(self):
        agents = [{"id": "a", "model": "claude-opus-5-6", "label": "hard part", "isWorking": True, "endedAt": None}]
        lines = [line for line in draw(changed(agents=agents)) if "Opus" in line]
        self.assertEqual(["main" in lines[0], "helper" in lines[1]], [True, True])

    def test_finished_subagent_leaves_after_5_seconds(self):
        def agent(ago):
            return [{"id": "a", "model": "claude-sonnet-5-6", "label": "old task", "isWorking": False, "endedAt": (NOW - ago) * 1000}]
        self.assertTrue([line for line in draw(changed(agents=agent(2))) if "old task" in line])
        self.assertFalse([line for line in draw(changed(agents=agent(6))) if "old task" in line])

    def test_waits_without_state(self):
        self.line(draw(None), "waiting for Claude…")

    def test_says_what_to_do_when_no_state_ever_comes(self):
        self.line(plain(models.render(None, 60, NOW, waited=10)), "waiting for Claude…")
        for width in (30, 60):
            lines = plain(models.render(None, width, NOW, waited=30))
            text = " ".join(" ".join(lines).split())
            self.assertIn("No data from the letscode-cli-hud plugin", text)
            self.assertIn("claude plugin update letscode-cli-hud@letscode-cli", text)
            self.assertIn("run letscode claude again", text)
            self.assertLessEqual(max(map(len, lines)), width)

    def test_forced_model_that_is_unavailable_is_shown(self):
        self.line(draw(changed(route={"mode": "forced", "reason": "haiku unavailable"})), "Haiku unavailable")
        self.line(draw(changed(route={"mode": "forced", "reason": "you chose it"})), "You chose the model")

    def test_fits_the_width(self):
        agents = [{"id": "a", "model": "claude-sonnet-5-6", "label": "a very long task name " * 9, "isWorking": True, "endedAt": None}]
        for width in (12, 30, 80):
            for state in (None, changed(agents=agents, route={"mode": "forced", "reason": "x" * 200})):
                self.assertLessEqual(max(map(models.cells, draw(state, width))), width)

    def test_control_characters_are_removed(self):
        agents = [{"id": "a", "model": "claude-sonnet-5-6", "label": "bad\x1b]0;title\x07\x1b[2J\r\nname\x9b", "isWorking": True, "endedAt": None}]
        lines = models.render(changed(agents=agents), 80, NOW)
        self.assertNotRegex("".join(plain(lines)), r"[\x00-\x1f\x7f-\x9f]")

    def test_wrong_shapes_do_not_crash(self):
        for fields in ({"agents": None}, {"agents": [1]}, {"tokens": []}, {"main": "x"}, {"fiveHour": {}}, {"route": None}, {"tokens": {"claude-opus-5-6": "x"}}):
            with self.subTest(fields):
                self.assertTrue(draw(changed(**fields)))


class Load(unittest.TestCase):
    def test_only_a_whole_current_state_is_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "s.json")
            self.assertIsNone(models.load(path))
            for text in ("{", "[]", "", json.dumps(changed(version=2))):
                with open(path, "w") as f:
                    f.write(text)
                self.assertIsNone(models.load(path), text)
            with open(path, "w") as f:
                json.dump(STATE, f)
            self.assertEqual(models.load(path), STATE)


class Program(unittest.TestCase):
    def run_until_parent_ends(self, home, run_id="letscode-cli-1-2"):
        parent = subprocess.Popen(["sleep", "60"])
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 20, 50, 0, 0))
        viewer = subprocess.Popen([sys.executable, SCRIPT, run_id, str(parent.pid)], stdin=slave, stdout=slave, stderr=slave, env={**os.environ, "HOME": home})
        os.close(slave)
        out, end = b"", time.time() + 5
        while time.time() < end and b"Opus 5.6" not in out:
            if select.select([master], [], [], 0.1)[0]:
                out += os.read(master, 65536)
        parent.kill()
        parent.wait()
        started = time.time()
        while viewer.poll() is None and time.time() - started < 5:
            if select.select([master], [], [], 0.05)[0]:
                try:
                    out += os.read(master, 65536)
                except OSError:
                    break
        code = viewer.wait(5)
        os.close(master)
        return out.decode(errors="replace"), code, time.time() - started

    def test_draws_then_ends_with_letscode_cli_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as home:
            folder = os.path.join(home, ".local/state/letscode-cli")
            os.makedirs(folder)
            mine, old, recent, other = (os.path.join(folder, n) for n in ("letscode-cli-1-2.json", "letscode-cli-3-4.json", "letscode-cli-5-6.json", "notes.txt"))
            for path in (mine, old, recent, other):
                with open(path, "w") as f:
                    json.dump(STATE, f)
            week_ago = time.time() - 8 * 86_400
            backup = old + '.bak'
            open(backup, 'w').close()
            os.utime(backup, (week_ago, week_ago))
            os.utime(old, (week_ago, week_ago))
            os.utime(other, (week_ago, week_ago))
            out, code, took = self.run_until_parent_ends(home)
            self.assertIn("Opus 5.6", out)
            self.assertEqual(code, 0)
            self.assertLess(took, 3)
            self.assertIn("\x1b[?25h", out)  # the cursor comes back
            self.assertEqual(sorted(os.listdir(folder)), ["letscode-cli-3-4.json.bak", "letscode-cli-5-6.json", "notes.txt"])

    def test_refuses_a_bad_run_id_or_pid(self):
        for args in (["../x", "1"], ["letscode-cli-1-2", "x"], []):
            done = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, timeout=5)
            self.assertEqual(done.returncode, 2, args)


if __name__ == "__main__":
    unittest.main()
