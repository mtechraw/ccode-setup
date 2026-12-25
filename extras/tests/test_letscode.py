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
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="letscode-test-"))
        self.addCleanup(shutil.rmtree, self.dir)
        for name in ("letscode", "letscode-cli", "letscode-cli-boot", "letscode-cli-models", "macos-panes.sh"):
            shutil.copy(os.path.join(EXTRAS, name), self.dir)
        for name in ("claude", "codex"):
            path = os.path.join(self.dir, name)
            with open(path, "w") as f:
                f.write(f'#!/bin/sh\nprintf "{name} hud=$LETSCODE_CLI_HUD"; printf " [%s]" "$@"; echo\n')
            os.chmod(path, 0o700)

    def run_it(self, *args, piped=False, command=None, **overrides):
        """The last line that claude or codex printed."""
        env = {"PATH": f"{self.dir}:/usr/bin:/bin", "HOME": self.dir, "TERM": "xterm", "LETSCODE_CLI_NO_BOOT": "1", "LETSCODE_CLI_NO_PANES": "1"}
        env.update(overrides)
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

    def test_claude_opens_the_letscode_cli_workspace(self):
        self.assertEqual(self.run_it("claude"), "claude hud=1 []")
        self.assertEqual(self.run_it("claude", "--resume", "a b"), "claude hud=1 [--resume] [a b]")

    def test_codex_opens_codex(self):
        self.assertEqual(self.run_it("codex"), "codex hud= []")
        self.assertEqual(self.run_it("codex", "resume", "--last"), "codex hud= [resume] [--last]")

    def test_macos_splits_interactive_sessions_only(self):
        tmux = os.path.join(self.dir, "tmux")
        with open(tmux, "w") as f:
            f.write("""#!/bin/bash
echo "$*" >> "$HOME/panes"
case "$1" in
  -L) shift 9; export TMUX=private; exec "$@" ;;
  split-window) echo %1 ;;
esac
""")
        os.chmod(tmux, 0o700)
        shutil.copy(os.path.join(EXTRAS, "letscode-hud"), self.dir)
        log = os.path.join(self.dir, "panes")
        for client, hud in (("codex", "letscode-hud"), ("claude", "letscode-cli-models")):
            with self.subTest(client=client):
                result = self.run_it(client, "--resume", "a; b", "", ";", "$(pwd)",
                                     OSTYPE="darwin", LETSCODE_CLI_NO_PANES="0")
                self.assertIn("[--resume] [a; b] [] [;] [$(pwd)]", result)
                with open(log) as f:
                    calls = f.read()
                self.assertEqual(calls.count("split-window"), 2)
                self.assertIn("split-window -vd -t %1", calls)
                self.assertIn(hud, calls)
                os.unlink(log)
                self.run_it(client, OSTYPE="darwin", LETSCODE_CLI_NO_PANES="0", LETSCODE_CLI_NO_HUD="1")
                with open(log) as f:
                    calls = f.read()
                self.assertEqual(calls.count("split-window"), 1)
                self.assertNotIn(hud, calls)
                os.unlink(log)
                self.run_it(client, OSTYPE="darwin", LETSCODE_CLI_NO_PANES="0", TMUX="existing")
                self.run_it(client, OSTYPE="darwin", LETSCODE_CLI_NO_PANES="0", SSH_CONNECTION="remote")
                self.run_it(client, OSTYPE="darwin")
                self.assertFalse(os.path.exists(log))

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
                os.chmod(os.path.join(self.dir, "realpath"), 0o700)
            self.assertEqual(self.run_it("claude", command=os.path.join(folder, "letscode")), "claude hud=1 []")

    def test_codex_dashboard_is_part_of_codex(self):
        with open(os.path.join(self.dir, "letscode-hud"), "w") as f:
            f.write('#!/bin/sh\necho "dashboard $*"\n')
        os.chmod(os.path.join(self.dir, "letscode-hud"), 0o700)
        self.assertEqual(self.run_it("codex", "models", "12"), "dashboard --attach 12")

    def test_batch_use_works_for_both(self):
        self.assertEqual(self.run_it("claude", "-p", "hi", piped=True), "claude hud= [-p] [hi]")
        self.assertEqual(self.run_it("codex", "exec", "hi", piped=True), "codex hud= [exec] [hi]")

    def test_a_codex_question_named_claude_is_not_a_choice(self):
        self.assertEqual(self.run_it("codex", "claude"), "codex hud= [claude]")
        # The same question after the new window has opened.
        payload = base64.b64encode(b"\0".join([self.dir.encode(), b"1", b"claude", b""])).decode()
        self.assertEqual(self.run_it("--letscode-cli-window", "letscode-cli-1-2", payload), "codex hud= [claude]")

    def test_codex_windows_terminal_shell_and_dashboard(self):
        for name, script in (
            ("cmd.exe", 'printf "%s\\n" "$@" > "$HOME/wt-args"'),
            ("letscode-hud", "exit 0"),
        ):
            path = os.path.join(self.dir, name)
            with open(path, "w") as f:
                f.write(f"#!/bin/sh\n{script}\n")
            os.chmod(path, 0o700)

        payload = base64.b64encode(f"{self.dir}\0{1}\0router-off\0".encode()).decode()
        log = os.path.join(self.dir, "wt-args")
        for no_panes, no_hud in (("0", "0"), ("0", "1"), ("1", "0")):
            with self.subTest(no_panes=no_panes, no_hud=no_hud):
                self.run_it("--letscode-cli-window", "letscode-cli-1-2", payload,
                            WSL_DISTRO_NAME="Debian", LETSCODE_CLI_NO_PANES=no_panes, LETSCODE_CLI_NO_HUD=no_hud)
                if no_panes == "1":
                    self.assertFalse(os.path.exists(log))
                    continue
                with open(log) as f:
                    args = f.read().splitlines()
                os.unlink(log)
                self.assertEqual(args[3:8], ["-w", "letscode-cli-1-2", "split-pane", "-V", "--size"])
                terminal = args.index("--letscode-cli-terminal")
                self.assertEqual(args[terminal - 1], os.path.join(self.dir, "letscode-cli"))
                self.assertEqual(base64.b64decode(args[terminal + 1]), os.fsencode(self.dir) + b"\0")
                self.assertEqual(args[-2:], ["move-focus", "left"])
                if no_hud == "0":
                    self.assertEqual(args[terminal + 2:terminal + 6], [";", "split-pane", "-H", "--size"])
                    self.assertEqual(args[-5], os.path.join(self.dir, "letscode-hud"))
                else:
                    self.assertEqual(args[terminal + 2:], [";", "move-focus", "left"])


if __name__ == "__main__":
    unittest.main()
