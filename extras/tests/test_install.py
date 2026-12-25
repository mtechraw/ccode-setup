#!/usr/bin/env python3
"""Tests for the plugins and commands that install.sh sets up. Run: python3 -I extras/tests/test_install.py

The installer runs in a temporary home folder, with a stand-in for claude that records how it was called.
"""
import hashlib
import os
from pathlib import Path
import runpy
from unittest.mock import Mock, patch
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
OWN = ["engineering-mentor@letscode-cli", "letscode-cli-hud@letscode-cli"]
SKILLS = ["agent-skills@addy-agent-skills", "superpowers@anthropic-plugin-directory"]
STAND_IN = """#!/bin/sh
echo "$*" >> "$HOME/calls"
case "$*" in
  "plugin marketplace add "*) touch "$HOME/registered" ;;
  "plugin marketplace list --json")
    if [ -f "$HOME/registered" ]; then
      echo '[{"name":"letscode-cli","source":"github","repo":"mtechraw/letscode-cli"}]'
    else
      echo '[]'
    fi ;;
esac
case "$*" in *"$FAIL_ON"*) [ -n "$FAIL_ON" ] && exit 1 ;; esac
exit 0
"""


class Install(unittest.TestCase):
    def install(self, *args, fail_on="", before=None):
        """Answers with the calls to claude and the installer's output."""
        with tempfile.TemporaryDirectory() as home:
            os.mkdir(os.path.join(home, "bin"))
            for name in ("tmux", "brew", "curl"):
                guard = Path(home, "bin", name)
                guard.write_text("#!/bin/sh\nexit 99\n")
                guard.chmod(0o700)
            path = os.path.join(home, "bin", "claude")
            with open(path, "w") as f:
                f.write(STAND_IN)
            os.chmod(path, 0o700)
            open(os.path.join(home, "calls"), "w").close()
            commands = os.path.join(home, ".local", "bin")
            os.makedirs(commands)
            for name, text in (before or {}).items():
                with open(os.path.join(commands, name), "w") as f:
                    f.write(text)
            env = {"HOME": home, "PATH": f"{home}/bin:/usr/bin:/bin", "FAIL_ON": fail_on}
            done = subprocess.run(["bash", os.path.join(REPO, "install.sh"), "--skip-codex", *args],
                                  env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.commands = {}
            for name in os.listdir(commands):
                self.assertTrue(os.access(os.path.join(commands, name), os.X_OK) or name in (before or {}), name)
                with open(os.path.join(commands, name)) as f:
                    self.commands[name] = f.read()
            shown = subprocess.run([os.path.join(commands, "letscode"), "claude", "--version"], env=env, capture_output=True, timeout=10)
            self.assertEqual(shown.returncode, 0, shown.stderr)
            with open(os.path.join(home, "calls")) as f:
                return f.read().splitlines()[:-1], done.stdout + done.stderr

    def installed(self, calls):
        return [c.split()[-1] for c in calls if c.startswith("plugin install ")]

    def test_renamed_checkout_registers_a_fresh_source_before_disabling_duplicates(self):
        module = runpy.run_path(os.path.join(REPO, "extras", "marketplace.py"))
        register = module["register"]
        old = {"name": "previous-name", "source": "directory", "path": REPO}
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, HOME=home):
            alias = Path(home) / ".local/share/letscode/marketplace"
            current = dict(old, name="letscode-cli", path=str(alias))
            cli = Mock()
            entries = Mock(side_effect=[[old], [old, current], [old, current], [old, current]])
            with patch.dict(register.__globals__, entries=entries, claude=cli):
                register(False)
                register(False)
                self.assertEqual(alias.resolve(), Path(REPO))
                cli.assert_called_once_with("marketplace", "add", str(alias))
                cli.return_value.stdout = """[
                  {"id":"previous-hud@previous-name","scope":"user","enabled":true},
                  {"id":"letscode-cli-hud@letscode-cli","scope":"user","enabled":true},
                  {"id":"engineering-mentor@previous-name","scope":"user","enabled":true}
                ]"""
                module["retire_duplicates"]()
                cli.assert_called_with("disable", "previous-hud@previous-name", "--scope", "user")
                self.assertEqual(cli.call_count, 3)

    def test_unexpected_marketplace_is_rejected(self):
        register = runpy.run_path(os.path.join(REPO, "extras", "marketplace.py"))["register"]
        wrong = dict(name="letscode-cli", source="github", repo="example/other")
        cli = Mock()
        with patch.dict(register.__globals__, entries=lambda: [wrong], claude=cli):
            with self.assertRaises(SystemExit):
                register(False)
            cli.assert_not_called()

    def test_adds_the_coding_skills(self):
        calls, _ = self.install()
        self.assertIn("plugin marketplace add mtechraw/letscode-cli --sparse .claude-plugin plugins", calls)
        self.assertEqual(self.installed(calls), OWN + SKILLS)
        self.assertIn("plugin marketplace add addyosmani/agent-skills", calls)

    def test_skip_skills_installs_only_our_plugins(self):
        calls, _ = self.install("--skip-skills")
        self.assertEqual(self.installed(calls), OWN)
        self.assertFalse([c for c in calls if "addyosmani" in c])

    def test_local_only_skips_plugins(self):
        self.assertEqual(self.install("--local-only")[0], [])

    def test_skip_plugins_installs_none(self):
        self.assertEqual(self.install("--skip-plugins")[0], [])

    def test_fresh_install_fetches_missing_clients_once_before_plugins(self):
        with tempfile.TemporaryDirectory() as home:
            tools = Path(home, "bin")
            tools.mkdir()
            (tools / "client").write_text(STAND_IN)
            (tools / "client").chmod(0o700)
            curl = tools / "curl"
            curl.write_text("""#!/bin/sh
case "$*" in
  *https://claude.ai/install.sh) name=claude ;;
  *https://chatgpt.com/codex/install.sh) name=codex ;;
  *) exit 99 ;;
esac
echo "download $name" >> "$HOME/calls"
echo 'mkdir -p "$HOME/.local/bin"'
echo 'cp "$HOME/bin/client" "$HOME/.local/bin/'"$name"'"'
""")
            curl.chmod(0o700)
            for name in ("brew", "tmux"):
                (tools / name).symlink_to(curl)
            env = {"HOME": home, "PATH": f"{tools}:/usr/bin:/bin", "FAIL_ON": ""}
            for client in ("claude", "codex"):
                script = ('mkdir -p "$HOME/.local/bin"\n'
                          f'cp "$HOME/bin/client" "$HOME/.local/bin/{client}"\n')
                env[f"LETSCODE_{client.upper()}_SHA256"] = hashlib.sha256(script.encode()).hexdigest()
            bad = subprocess.run(["bash", os.path.join(REPO, "install.sh"), "--skip-skills"],
                                 env=dict(env, LETSCODE_CLAUDE_SHA256="0" * 64), capture_output=True)
            self.assertNotEqual(bad.returncode, 0)
            self.assertFalse(Path(home, ".local/bin/claude").exists())
            Path(home, "calls").write_text("")
            for _ in range(2):
                result = subprocess.run(["bash", os.path.join(REPO, "install.sh"), "--skip-skills"],
                                        env=env, capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            calls = Path(home, "calls").read_text().splitlines()
            self.assertEqual([c for c in calls if c.startswith("download ")],
                             ["download claude", "download codex"])
            self.assertLess(calls.index("download codex"), calls.index("plugin marketplace list --json"))
            self.assertTrue(Path(home, ".local/share/letscode/macos-panes.sh").exists())

    def test_a_missing_skill_pack_does_not_stop_the_install(self):
        calls, out = self.install(fail_on="agent-skills")
        self.assertIn("superpowers@anthropic-plugin-directory", self.installed(calls))
        self.assertIn("could not install agent-skills", out)
        self.assertIn("letscode launcher", out)

    def test_letscode_is_the_only_command(self):
        self.install()
        self.assertEqual(sorted(self.commands), ["letscode"])

    def test_old_commands_are_removed_but_not_somebody_elses(self):
        old = {"letscode-cli": "#!/bin/sh\nLETSCODE_CLI_HUD=1 exec claude\n", "letscode-cli-boot": "# LETSCODE_CLI_NO_BOOT\n", "letscode-cli-models": "# letscode-cli-hud\n", "letscode-hud": "# a letscode pane\n"}
        self.install(before=old)
        self.assertEqual(sorted(self.commands), ["letscode"])
        self.install(before={"letscode-cli": "#!/bin/sh\ncodex # my own tool\n"})
        self.assertIn("my own tool", self.commands["letscode-cli"])


if __name__ == "__main__":
    unittest.main()
