#!/usr/bin/env python3
"""Tests for how extras/letscode picks Claude or Codex. Run: python3 -I extras/tests/test_letscode.py

It runs in a pseudo-terminal, with stand-ins for claude and codex that print how they were called.
"""
import base64
import os
import pty
import shutil
import subprocess
import tempfile
import unittest

EXTRAS = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


class Letscode(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="letscode-test-")
        self.addCleanup(shutil.rmtree, self.dir)
        for name in ("letscode", "ccode", "ccode-boot", "ccode-models"):
            shutil.copy(os.path.join(EXTRAS, name), self.dir)
        for name in ("claude", "codex"):
            path = os.path.join(self.dir, name)
            with open(path, "w") as f:
                f.write(f'#!/bin/sh\nprintf "{name} hud=$CCODE_HUD"; printf " [%s]" "$@"; echo\n')
            os.chmod(path, 0o755)

    def run_it(self, *args, piped=False, command=None):
        """The last line that claude or codex printed."""
        env = {"PATH": f"{self.dir}:/usr/bin:/bin", "HOME": self.dir, "TERM": "xterm", "CCODE_NO_BOOT": "1", "CCODE_NO_PANES": "1"}
        command = [command or os.path.join(self.dir, "letscode"), *args]
        if piped:
            return subprocess.run(command, env=env, input="", capture_output=True, text=True, timeout=10).stdout.strip()
        master, slave = pty.openpty()
        process = subprocess.Popen(command, env=env, stdin=slave, stdout=slave, stderr=slave, cwd=self.dir)
        os.close(slave)
        out = b""
        while True:
            try:
                data = os.read(master, 65536)
            except OSError:
                break
            if not data:
                break
            out += data
        process.wait(10)
        os.close(master)
        return out.decode().strip().splitlines()[-1]

    def test_claude_opens_the_ccode_workspace(self):
        self.assertEqual(self.run_it("claude"), "claude hud=1 []")
        self.assertEqual(self.run_it("claude", "--resume", "a b"), "claude hud=1 [--resume] [a b]")

    def test_codex_opens_codex(self):
        self.assertEqual(self.run_it("codex"), "codex hud= []")
        self.assertEqual(self.run_it("codex", "resume", "--last"), "codex hud= [resume] [--last]")

    def test_anything_else_opens_nothing_and_shows_the_two_commands(self):
        for args, code in (([], 2), (["resume", "--last"], 2), (["fix the claude login"], 2), (["models"], 2), (["--model", "custom"], 2), (["--help"], 0)):
            done = subprocess.run([os.path.join(self.dir, "letscode"), *args], capture_output=True, text=True, timeout=10,
                                  env={"PATH": f"{self.dir}:/usr/bin:/bin", "HOME": self.dir})
            out = done.stdout + done.stderr
            self.assertEqual(done.returncode, code, args)
            self.assertIn("letscode claude", out)
            self.assertIn("letscode codex", out)
            self.assertNotIn("hud=", out)

    def test_works_through_the_installed_link(self):
        folder = os.path.join(self.dir, "bin")
        os.mkdir(folder)
        os.symlink(os.path.join(self.dir, "letscode"), os.path.join(folder, "letscode"))
        for realpath_works in (True, False):  # older macOS has no realpath
            if not realpath_works:
                with open(os.path.join(self.dir, "realpath"), "w") as f:
                    f.write("#!/bin/sh\nexit 127\n")
                os.chmod(os.path.join(self.dir, "realpath"), 0o755)
            self.assertEqual(self.run_it("claude", command=os.path.join(folder, "letscode")), "claude hud=1 []")

    def test_codex_dashboard_is_part_of_codex(self):
        with open(os.path.join(self.dir, "letscode-hud"), "w") as f:
            f.write('#!/bin/sh\necho "dashboard $*"\n')
        os.chmod(os.path.join(self.dir, "letscode-hud"), 0o755)
        self.assertEqual(self.run_it("codex", "models", "12"), "dashboard --attach 12")

    def test_batch_use_works_for_both(self):
        self.assertEqual(self.run_it("claude", "-p", "hi", piped=True), "claude hud= [-p] [hi]")
        self.assertEqual(self.run_it("codex", "exec", "hi", piped=True), "codex hud= [exec] [hi]")

    def test_a_codex_question_named_claude_is_not_a_choice(self):
        self.assertEqual(self.run_it("codex", "claude"), "codex hud= [claude]")
        # The same question after the new window has opened.
        payload = base64.b64encode(b"\0".join([self.dir.encode(), b"1", b"claude", b""])).decode()
        self.assertEqual(self.run_it("--ccode-window", "ccode-1-2", payload), "codex hud= [claude]")


if __name__ == "__main__":
    unittest.main()
