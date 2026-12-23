#!/usr/bin/env python3
"""Tests for extras/letscode-cli. Run: python3 -I extras/tests/test_letscode_cli.py

The launcher runs in a pseudo-terminal, with stand-ins for claude, cmd.exe and the boot screen that record how they were called.
"""
import json
import os
import pty
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

EXTRAS = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
KEPT = ("LETSCODE_CLI_HUD", "LETSCODE_CLI_RUN_ID", "LETSCODE_CLI_COLS", "LETSCODE_CLI_FORCED_MODEL", "LETSCODE_CLI_WT_PROFILE", "LETSCODE_CLI_NO_BOOT", "CLAUDE_CODE_NO_FLICKER")
STAND_IN = f"""#!{sys.executable} -I
import json, os, sys
name = os.path.basename(sys.argv[0])
record = {{"name": name, "args": sys.argv[1:], "cwd": os.getcwd(), "pid": os.getpid(),
          "env": {{k: os.environ[k] for k in {KEPT!r} if k in os.environ}}}}
with open(os.environ["CALLS"], "a") as f:
    f.write(json.dumps(record) + "\\n")
sys.exit(int(os.environ.get("FAIL_" + name.replace(".", "_").replace("-", "_"), "0")))
"""
RUN_ID = r"letscode-cli-[0-9]+-[0-9]+"


class Launcher(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="letscode-cli-test-"))
        self.addCleanup(shutil.rmtree, self.dir)
        self.bin = os.path.join(self.dir, "bin")
        os.mkdir(self.bin)
        shutil.copy(os.path.join(EXTRAS, "letscode-cli"), self.bin)
        shutil.copy(os.path.join(EXTRAS, "macos-panes.sh"), self.bin)
        for name in ("claude", "cmd.exe", "letscode-cli-boot", "letscode-cli-models"):
            path = os.path.join(self.bin, name)
            with open(path, "w") as f:
                f.write(STAND_IN)
            os.chmod(path, 0o700)
        self.calls = os.path.join(self.dir, "calls")

    def run_letscode_cli(self, *args, cwd=None, wsl=True, piped=False, drop=(), **env):
        """Runs letscode-cli; answers with its calls by name, its output and its exit code."""
        open(self.calls, "w").close()
        full = {k: v for k, v in os.environ.items() if not re.match(r"LETSCODE_CLI|WT_|SSH_|WSL_|CLAUDE", k)}
        full.update(PATH=f"{self.bin}:/usr/bin:/bin", CALLS=self.calls, TERM="xterm", **env)
        if wsl:
            full["WSL_DISTRO_NAME"] = "Debian"
        for name in drop:
            os.remove(os.path.join(self.bin, name))
        command = [os.path.join(self.bin, "letscode-cli"), *args]
        if piped:
            done = subprocess.run(command, input="hi", capture_output=True, text=True, env=full, cwd=cwd or self.dir, timeout=10)
            out, code = done.stdout + done.stderr, done.returncode
        else:
            master, slave = pty.openpty()
            process = subprocess.Popen(command, stdin=slave, stdout=slave, stderr=slave, env=full, cwd=cwd or self.dir, start_new_session=True)
            os.close(slave)
            data, end = b"", time.time() + 10
            while time.time() < end:
                if select.select([master], [], [], 0.02)[0]:
                    try:
                        chunk = os.read(master, 65536)
                        if not chunk:  # macOS returns EOF when the last slave closes.
                            break
                        data += chunk
                    except OSError:
                        break
                elif process.poll() is not None:
                    break
            out, code = data.decode(errors="replace"), process.wait(5)
            os.close(master)
        with open(self.calls) as f:
            records = [json.loads(line) for line in f]
        return {n: [r for r in records if r["name"] == n] for n in ("claude", "cmd.exe", "letscode-cli-boot")}, out, code

    def open_window(self, *args, **options):
        """The first half: what letscode-cli asks Windows Terminal for, and the arguments for the second half."""
        calls, out, code = self.run_letscode_cli(*args, **options)
        self.assertEqual((len(calls["cmd.exe"]), len(calls["claude"]), code), (1, 0, 0), out)
        asked = calls["cmd.exe"][0]["args"]
        return asked, asked[asked.index("--letscode-cli-window"):]

    # ---- plain claude

    def test_batch_use_is_plain_claude(self):
        for args in (["-p", "hi"], ["--print", "hi"], ["--model", "sonnet", "-p", "hi"], ["-cp", "hi"], ["mcp", "list"], ["plugin", "list"],
                     ["doctor"], ["update"], ["agents"], ["attach", "x"], ["--version"], ["-v"], ["--help"], ["-h"], ["--bg", "do it"], ["--cloud", "x"]):
            with self.subTest(args):
                calls, out, _ = self.run_letscode_cli(*args)
                self.assertEqual([c["args"] for c in calls["claude"]], [args], out)
                self.assertEqual(calls["claude"][0]["env"], {})
                self.assertEqual((calls["cmd.exe"], calls["letscode-cli-boot"]), ([], []))

    def test_pipes_are_plain_claude(self):
        calls, _, _ = self.run_letscode_cli("explain", piped=True)
        self.assertEqual(calls["claude"][0]["args"], ["explain"])
        self.assertEqual((calls["claude"][0]["env"], calls["cmd.exe"]), ({}, []))

    def test_batch_use_inside_a_chat_does_not_inherit_letscode_cli(self):
        inherited = {"LETSCODE_CLI_HUD": "1", "LETSCODE_CLI_RUN_ID": "letscode-cli-1-2", "LETSCODE_CLI_COLS": "99", "LETSCODE_CLI_FORCED_MODEL": "haiku"}
        for args, piped in ((["-p", "hi"], False), (["mcp", "list"], False), (["explain"], True)):
            calls, _, _ = self.run_letscode_cli(*args, piped=piped, **inherited)
            self.assertEqual(calls["claude"][0]["env"], {}, args)

    def test_a_question_that_mentions_a_flag_still_opens_the_window(self):
        self.open_window("what does -p do?")
        self.open_window("--", "-p")

    # ---- the window

    def test_opens_one_maximized_window(self):
        asked, inner = self.open_window()
        self.assertEqual(asked[:3], ["/d", "/c", "wt.exe"])
        self.assertRegex(" ".join(asked), rf"wt\.exe -w ({RUN_ID}) --maximized new-tab .*wsl\.exe -d Debian -u \S+ --exec /bin/bash -li \S+/letscode-cli --letscode-cli-window \1 ")
        self.assertEqual(len(inner), 3)

    def test_folder_and_arguments_arrive_unchanged(self):
        folder = os.path.join(self.dir, "a b;c'd é $HOME \"q\"")
        os.mkdir(folder)
        args = ["--resume", 'x "y"; z', "", "%PATH% & dir", "नमस्ते", "a\nb"]
        _, inner = self.open_window(*args, cwd=folder)
        self.assertRegex(inner[2], r"^[A-Za-z0-9+/=]+$")
        calls, out, _ = self.run_letscode_cli(*inner, cwd="/")
        self.assertEqual((calls["claude"][0]["cwd"], calls["claude"][0]["args"]), (folder, args), out)

    def test_inner_start_splits_the_window_in_order(self):
        _, inner = self.open_window()
        calls, _, _ = self.run_letscode_cli(*inner)
        self.assertEqual(len(calls["cmd.exe"]), 1)
        asked, claude = calls["cmd.exe"][0]["args"], calls["claude"][0]
        self.assertRegex(" ".join(asked), (
            rf"wt\.exe -w {inner[1]} split-pane -V --size 0\.3 .*--letscode-cli-terminal \S+ ; "
            rf"split-pane -H --size 0\.5 .*/letscode-cli-models {inner[1]} {claude['pid']} ; move-focus left$"))
        self.assertEqual({k: claude["env"].get(k) for k in ("LETSCODE_CLI_HUD", "LETSCODE_CLI_RUN_ID", "CLAUDE_CODE_NO_FLICKER")},
                         {"LETSCODE_CLI_HUD": "1", "LETSCODE_CLI_RUN_ID": inner[1], "CLAUDE_CODE_NO_FLICKER": "1"})
        self.assertRegex(claude["env"]["LETSCODE_CLI_COLS"], r"^\d+$")
        self.assertNotIn("LETSCODE_CLI_WT_PROFILE", claude["env"])
        self.assertEqual(len(calls["letscode-cli-boot"]), 1)

    def test_side_terminal_opens_in_the_same_folder(self):
        folder = os.path.join(self.dir, "x; y")
        os.mkdir(folder)
        _, inner = self.open_window(cwd=folder)
        calls, _, _ = self.run_letscode_cli(*inner)
        asked = calls["cmd.exe"][0]["args"]
        at = asked.index("--letscode-cli-terminal")
        shell = os.path.join(self.dir, "shell")
        with open(shell, "w") as f:
            f.write("#!/bin/sh\npwd\n")
        os.chmod(shell, 0o700)
        _, out, _ = self.run_letscode_cli(*asked[at:at + 2], cwd="/", SHELL=shell)
        self.assertIn(folder, out)

    def test_no_boot_reaches_the_new_window(self):
        _, inner = self.open_window(LETSCODE_CLI_NO_BOOT="1")
        calls, _, _ = self.run_letscode_cli(*inner)
        self.assertEqual(calls["claude"][0]["env"].get("LETSCODE_CLI_NO_BOOT"), "1")

    def test_terminal_profile_uses_its_own_window(self):
        calls, _, _ = self.run_letscode_cli(LETSCODE_CLI_WT_PROFILE="1")
        asked = " ".join(calls["cmd.exe"][0]["args"])
        self.assertEqual(len(calls["cmd.exe"]), 1)
        self.assertIn("wt.exe -w 0 split-pane", asked)
        self.assertRegex(calls["claude"][0]["env"]["LETSCODE_CLI_RUN_ID"], f"^{RUN_ID}$")

    def test_forced_model_is_passed_on(self):
        for args, model in ((["--model", "haiku"], "haiku"), (["--model=opus"], "opus"), (["hi"], None)):
            _, inner = self.open_window(*args)
            calls, _, _ = self.run_letscode_cli(*inner)
            self.assertEqual(calls["claude"][0]["env"].get("LETSCODE_CLI_FORCED_MODEL"), model)
            self.assertEqual(calls["claude"][0]["args"], args)

    # ---- no window

    def assert_in_this_tab(self, result, says=None):
        calls, out, _ = result
        self.assertEqual(calls["claude"][0]["env"].get("LETSCODE_CLI_HUD"), "1", out)
        self.assertNotIn("LETSCODE_CLI_RUN_ID", calls["claude"][0]["env"])
        self.assertEqual(calls["claude"][0]["args"], ["hello"])
        if says:
            self.assertEqual(len([line for line in out.splitlines() if says in line]), 1, out)

    def test_runs_here_when_no_window_is_possible(self):
        self.assert_in_this_tab(self.run_letscode_cli("hello", LETSCODE_CLI_NO_PANES="1"))
        self.assert_in_this_tab(self.run_letscode_cli("hello", SSH_CONNECTION="1"), "without side panes")
        self.assert_in_this_tab(self.run_letscode_cli("hello", wsl=False, OSTYPE="linux-gnu"), "without side panes")
        self.assert_in_this_tab(self.run_letscode_cli("hello", FAIL_cmd_exe="1"), "without side panes")
        self.assert_in_this_tab(self.run_letscode_cli("hello", drop=["cmd.exe"]), "without side panes")

    def test_no_panes_never_calls_windows(self):
        calls, _, _ = self.run_letscode_cli("hello", LETSCODE_CLI_NO_PANES="1")
        self.assertEqual(calls["cmd.exe"], [])

    def test_a_very_long_question_runs_here(self):
        calls, _, _ = self.run_letscode_cli("x" * 9_000)
        self.assertEqual((calls["cmd.exe"], len(calls["claude"][0]["args"][0])), ([], 9_000))

    def test_failed_split_still_starts_claude(self):
        _, inner = self.open_window("hello")
        self.assert_in_this_tab(self.run_letscode_cli(*inner, FAIL_cmd_exe="1"), "without side panes")

    def test_claude_exit_code_is_kept(self):
        _, _, code = self.run_letscode_cli("hello", LETSCODE_CLI_NO_PANES="1", FAIL_claude="3")
        self.assertEqual(code, 3)


if __name__ == "__main__":
    unittest.main()
