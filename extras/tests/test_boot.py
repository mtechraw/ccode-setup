"""Exercise the shared intro through both launchers without starting a real chat."""
import base64
import fcntl
import os
from pathlib import Path
import pty
import runpy
import select
import struct
import subprocess
import tempfile
import termios
import time
import unittest

EXTRAS = Path(__file__).resolve().parents[1]
BOOT = runpy.run_path(str(EXTRAS / "letscode-cli-boot"))


class Boot(unittest.TestCase):
    def test_turn_and_layout(self):
        frame = BOOT["frame"]
        first = frame(80, 24, 0)
        self.assertIn("\033[16;38H\033[1maicode", first)
        self.assertIn("by mukesh", first)
        self.assertNotEqual(first, frame(80, 24, .25))
        self.assertEqual(first, frame(80, 24, 1))
        self.assertIn("aicode", frame(14, 5, .5))
        self.assertEqual(frame(4, 1, .5), "")

    def launch(self, name, *args, skip=False):
        with tempfile.TemporaryDirectory() as folder:
            for cli in ("claude", "codex"):
                stub = Path(folder) / cli
                stub.write_text('#!/bin/sh\necho "started $*"\n')
                stub.chmod(0o700)
            env = dict(PATH=f"{folder}:/usr/bin:/bin", TERM="xterm", HOME=folder,
                       LETSCODE_CLI_NO_PANES="1", LETSCODE_NO_ROUTER="1", LANG="en_US.UTF-8")
            master, slave = pty.openpty()
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
            self.addCleanup(os.close, master)
            self.addCleanup(os.close, slave)
            saved = termios.tcgetattr(slave)
            with subprocess.Popen([EXTRAS / name, *args], env=env, stdin=slave,
                                  stdout=slave, stderr=slave) as child:
                data = b""
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    if select.select([master], [], [], .05)[0]:
                        data += os.read(master, 65536)
                        if skip and b"by mukesh" in data:
                            os.write(master, b"x")
                            skip = False
                    elif child.poll() is not None:
                        break
                self.assertEqual(child.wait(timeout=1), 0, data)
            restored = termios.tcgetattr(slave)
            # BSD sets PENDIN when restoring canonical input until the next read.
            if hasattr(termios, "PENDIN"):
                restored[3] &= ~termios.PENDIN
                saved[3] &= ~termios.PENDIN
            self.assertEqual(restored, saved)
            return data

    def test_launchers(self):
        for name, tool in (("letscode-cli", ()), ("letscode", ("codex",))):
            with self.subTest(name=name):
                data = self.launch(name, *tool, "hello", skip=name == "letscode-cli")
                self.assertEqual(data.count(b"\033[?1049h"), 1)
                self.assertIn(b"by mukesh", data)
                self.assertIn(b"\033[?25h\033[?1049lstarted hello", data)
                if name == "letscode-cli":
                    self.assertLess(data.count(b"aicode"), 10)
                else:
                    self.assertGreater(data.count(b"aicode"), 10)
                self.assertEqual(self.launch(name, *tool, "--help").strip(), b"started --help")

    def test_codex_window_skip(self):
        payload = base64.b64encode(b"/tmp\0001\000resume\000--last\000").decode()
        data = self.launch("letscode", "--letscode-cli-window", "letscode-cli-1-2", payload)
        self.assertEqual(data.strip(), b"started resume --last")


if __name__ == "__main__":
    unittest.main()
