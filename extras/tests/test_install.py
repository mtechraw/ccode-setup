#!/usr/bin/env python3
"""Tests for the plugin part of install.sh. Run: python3 -I extras/tests/test_install.py

The installer runs in a temporary home folder, with a stand-in for claude that records how it was called.
"""
import os
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
OWN = ["engineering-mentor@ccode-setup", "ccode-hud@ccode-setup"]
SKILLS = ["agent-skills@addy-agent-skills", "superpowers@anthropic-plugin-directory"]
STAND_IN = """#!/bin/sh
echo "$*" >> "$HOME/calls"
case "$*" in *"$FAIL_ON"*) [ -n "$FAIL_ON" ] && exit 1 ;; esac
exit 0
"""


class Install(unittest.TestCase):
    def install(self, *args, fail_on=""):
        """Answers with the calls to claude and the installer's output."""
        with tempfile.TemporaryDirectory() as home:
            os.mkdir(os.path.join(home, "bin"))
            path = os.path.join(home, "bin", "claude")
            with open(path, "w") as f:
                f.write(STAND_IN)
            os.chmod(path, 0o755)
            open(os.path.join(home, "calls"), "w").close()
            env = {"HOME": home, "PATH": f"{home}/bin:/usr/bin:/bin", "FAIL_ON": fail_on}
            done = subprocess.run(["bash", os.path.join(REPO, "install.sh"), "--skip-codex", *args],
                                  env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            with open(os.path.join(home, "calls")) as f:
                return f.read().splitlines(), done.stdout + done.stderr

    def installed(self, calls):
        return [c.split()[-1] for c in calls if c.startswith("plugin install ")]

    def test_adds_the_coding_skills(self):
        calls, _ = self.install()
        self.assertEqual(self.installed(calls), OWN + SKILLS)
        self.assertIn("plugin marketplace add addyosmani/agent-skills", calls)

    def test_skip_skills_installs_only_our_plugins(self):
        calls, _ = self.install("--skip-skills")
        self.assertEqual(self.installed(calls), OWN)
        self.assertFalse([c for c in calls if "addyosmani" in c])

    def test_skip_plugins_installs_none(self):
        self.assertEqual(self.install("--skip-plugins")[0], [])

    def test_a_missing_skill_pack_does_not_stop_the_install(self):
        calls, out = self.install(fail_on="agent-skills")
        self.assertIn("superpowers@anthropic-plugin-directory", self.installed(calls))
        self.assertIn("could not install agent-skills", out)
        self.assertIn("ccode launcher", out)


if __name__ == "__main__":
    unittest.main()
