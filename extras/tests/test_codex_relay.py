import asyncio
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

EXTRAS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXTRAS))
from codex_relay import Rater, frame, handshake, pinned, rating_params, receive
from codex_router import LUNA


FAKE_SCREEN = """import os, socket, sys, time
s = socket.socket(socket.AF_UNIX)
s.connect(sys.argv[1][len("unix://"):])
s.sendall(b"GET /rpc HTTP/1.1\\r\\nUpgrade: websocket\\r\\nSec-WebSocket-Version: 13\\r\\n"
          b"Sec-WebSocket-Key: MDEyMzQ1Njc4OWFiY2RlZg==\\r\\n\\r\\n")
s.recv(999)
if len(sys.argv) > 4:  # open a chat, then lose the connection
    def send(text):
        s.sendall(bytes([129, 254]) + len(text).to_bytes(2, "big") + b"\\0\\0\\0\\0" + text)
    send(b'{"id":1,"method":"thread/start","params":{"pad":"' + b"x" * 150 + b'"}}')
    s.recv(999)
    s.close()
    sys.exit(1)
s.sendall(bytes([136, 128]) + b"aaaa")
time.sleep(float(sys.argv[2]))
sys.exit(int(sys.argv[3]))
"""


class Socket(unittest.IsolatedAsyncioTestCase):
    async def test_masked_fragmented_and_ping(self):
        reader = asyncio.StreamReader()
        class Writer:
            def write(self, data):
                self.data = data
        writer = Writer()
        for header, raw in [(1,b'{"id":'), (137,b'ok'), (128,b'3}')]:
            reader.feed_data(bytes([header,128+len(raw)]) + b'aaaa' + bytes(n ^ 97 for n in raw))
        self.assertEqual(await receive(reader, writer), {"id": 3})
        self.assertEqual(writer.data, frame(b"ok", 10))

    async def test_invalid_handshake(self):
        reader = asyncio.StreamReader()
        reader.feed_data(b"POST / HTTP/1.1\r\n\r\n")
        with self.assertRaises(ValueError):
            await handshake(reader, None)

    def test_isolated_rating(self):
        p = rating_params()
        self.assertTrue(p["ephemeral"] and p["isolatedDynamicTools"])
        self.assertEqual(p["dynamicTools"], [])
        self.assertEqual(p["environments"], [])
        self.assertEqual(p["approvalPolicy"], "never")
        self.assertEqual(p["sandbox"], "read-only")

    async def test_rating_requires_isolation_before_sending_text(self):
        for flags in ({}, {"isolatedDynamicTools": False}):
            with self.subTest(flags=flags):
                rater = Rater()
                proc = rater.proc = Mock(returncode=None)
                rater.call = AsyncMock(return_value=dict(model=LUNA, thread={"id": "test"}, **flags))
                with self.assertRaisesRegex(ValueError, "classifier isolation"):
                    await rater("dummy request", "dummy answer")
                rater.call.assert_awaited_once_with("thread/start", **rating_params())
                proc.kill.assert_called_once_with()
                self.assertIsNone(rater.proc)

    def test_model_flags(self):
        for args in [["--model", "custom"], ["resume", "--model=custom"], ["-mcustom"], ["--oss"],
                     ["--local-provider", "ollama"], ["--local-provider=ollama"], ["-p", "work"], ["-pwork"],
                     ["--profile", "work"], ["--profile=work"], ["-c", 'model="x"'], ['-cmodel="x"'],
                     ["--config", "model_provider=x"], ['--config=model="x"'], ["-c", "model_providers.x.name=1"]]:
            self.assertTrue(pinned(args), args)
        for args in [["--", "--model"], ["-c", 'model_reasoning_effort="high"'], ["-c"], ["explain --oss"],
                     ["-s", "read-only"]]:
            self.assertFalse(pinned(args), args)

    def test_missing_relay(self):
        import pty
        import shutil
        with tempfile.TemporaryDirectory() as folder:
            launcher = Path(folder) / "letscode"
            shutil.copy(EXTRAS / "letscode", launcher)
            for name in ("letscode-cli-boot", "codex"):
                cmd = Path(folder) / name
                cmd.write_text("#!/bin/sh\n" + ('echo "plain $*"' if name == "codex" else "exit 0"))
                cmd.chmod(0o700)
            master, slave = pty.openpty()
            self.addCleanup(os.close, master)
            self.addCleanup(os.close, slave)
            result = subprocess.run([launcher, "codex", "resume", "--last"], stdin=slave, stdout=slave,
                                    stderr=subprocess.PIPE, env=dict(PATH=folder+":/bin:/usr/bin"), timeout=5)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(len(result.stderr.splitlines()), 1)
            self.assertIn(b"normal Codex", result.stderr)
            self.assertEqual(os.read(master, 500).strip(), b"plain resume --last")

    def test_crashed_server_opens_plain_codex(self):
        import pty
        with tempfile.TemporaryDirectory() as folder:
            stub = Path(folder) / "codex"
            stub.write_text("""#!/bin/sh
case "$1" in
  app-server) exit 1 ;;
  --remote) exec sleep 6 ;;
  *) echo "plain $*" ;;
esac
""")
            stub.chmod(0o700)
            master, slave = pty.openpty()
            self.addCleanup(os.close, master)
            self.addCleanup(os.close, slave)
            result = subprocess.run([EXTRAS/"letscode", "codex", "hello"], stdin=slave, stdout=slave,
                                    stderr=subprocess.PIPE, timeout=4,
                                    env=dict(PATH=folder+":/bin:/usr/bin", LETSCODE_CLI_NO_BOOT="1", HOME=folder))
            self.assertEqual(len(result.stderr.splitlines()), 1)
            self.assertIn(b"normal Codex", result.stderr)
            self.assertEqual(os.read(master, 500).strip(), b"plain hello")

    def screen(self, remote, *args):
        """Run the launcher with a stand-in Codex whose --remote screen does what `remote` says."""
        import pty
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "screen.py").write_text(FAKE_SCREEN)
            stub = Path(folder) / "codex"
            stub.write_text(f"""#!/bin/sh
echo "$*" >> {folder}/calls
case "$1" in
  app-server) [ $# -gt 2 ] || exit 1
    read -r line; echo '{{"id":1,"result":{{"thread":{{"id":"chat-1"}},"model":"m"}}}}'; exec cat >&2 ;;
  --remote) {remote.format(python=sys.executable, folder=folder)} ;;
esac
""")
            stub.chmod(0o700)
            master, slave = pty.openpty()
            self.addCleanup(os.close, master)
            self.addCleanup(os.close, slave)
            result = subprocess.run([EXTRAS/"letscode", "codex", *args], stdin=slave, stdout=slave,
                                    stderr=subprocess.PIPE, timeout=20,
                                    env=dict(PATH=folder+":/bin:/usr/bin", LETSCODE_CLI_NO_BOOT="1", HOME=folder))
            calls = (Path(folder) / "calls").read_text().splitlines()
            return result, [c for c in calls if not c.startswith("app-server")]

    def test_quitting_never_reopens_codex(self):
        for code in (0, 3):  # the real screen needs more than two seconds to close
            result, calls = self.screen("exec {python} {folder}/screen.py \"$2\" 2.6 " + str(code))
            self.assertEqual(len(calls), 1, calls)
            self.assertEqual(result.returncode, code)
            self.assertNotIn(b"unavailable", result.stderr)

    def test_a_crash_never_drops_the_options(self):
        crash = "exec {python} {folder}/screen.py \"$2\" 0 0 crash"
        result, calls = self.screen(crash, "-s", "read-only")
        self.assertEqual(calls[1:], [], calls)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"letscode codex", result.stderr)

    def test_a_screen_that_ends_by_itself_is_not_run_again(self):
        result, calls = self.screen("exit 0")
        self.assertEqual((result.returncode, len(calls)), (0, 1), calls)

    def test_session_commands_run_once_without_the_relay(self):
        for name in ("agents", "archive", "delete", "unarchive", "queue", "remote-control",
                     "migrate-rollouts", "migrate-nfs-db", "exec-server"):
            self.assertEqual(self.screen("exit 1", name, "x")[1], [name + " x"])

    def test_hud_selection(self):
        hud = runpy.run_path(str(EXTRAS / "letscode-hud"))
        self.assertEqual(hud["choose_pid"]([123], []), 123)
        self.assertEqual(hud["choose_pid"]([123, 456], ["456"]), 456)
        with self.assertRaises(SystemExit):
            hud["choose_pid"]([123, 456], [])

    def test_hud(self):
        hud = runpy.run_path(str(EXTRAS / "letscode-hud"))
        session = hud["Session"]()
        session.item(dict(type="CommandExecution", command=["client", "--token", "placeholder"]), True)
        self.assertNotIn("placeholder", str(session.commands))
        self.assertEqual(hud["TABS"][0], "Models")
        rows = hud["model_rows"]([dict(model="custom", role="sub", working=True,
                                       tokens=3456, reason="quick helper")], 40)
        text = " ".join(line for line, style in rows)
        for word in ("custom", "sub", "working", "3,456", "quick helper"):
            self.assertIn(word, text)

    def test_dashboard_discovers_private_session_in_custom_temp_directory(self):
        hud = runpy.run_path(str(EXTRAS / "letscode-hud"))
        with tempfile.TemporaryDirectory() as root, patch("tempfile.gettempdir", return_value=root):
            pid = os.getpid()
            folder = Path(root) / f"letscode-{os.getuid()}-{pid}"
            folder.mkdir(mode=0o700)
            (folder / "models.json").write_text('[{"role":"main"}]')
            self.assertEqual(list(hud["active_sessions"]()), [pid])
            self.assertEqual(hud["read_models"](pid), [{"role": "main"}])


if __name__ == "__main__":
    unittest.main()
