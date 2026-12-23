"""Private WebSocket to Codex stdio bridge for one interactive launcher."""
import asyncio
import base64
import hashlib
import json
import os
import re
import shutil
import signal
import struct
import sys
import tempfile
import termios
from pathlib import Path

from codex_router import LUNA, RULES, SCHEMA, Router, catalog_effort, helper_args, prompt

LIMIT = 64 * 1024 * 1024
GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


async def handshake(reader, writer):
    request = await reader.readuntil(b"\r\n\r\n")
    lines = request.split(b"\r\n")
    if lines[0] != b"GET /rpc HTTP/1.1":
        raise ValueError("unexpected socket request")
    headers = {}
    for line in lines[1:-2]:
        key, value = line.split(b":", 1)
        headers[key.lower()] = value.strip()
    key = headers.get(b"sec-websocket-key", b"")
    if (headers.get(b"upgrade", b"").lower() != b"websocket"
            or headers.get(b"sec-websocket-version") != b"13"
            or len(base64.b64decode(key, validate=True)) != 16):
        raise ValueError("invalid upgrade")
    # RFC 6455 specifies SHA-1 for handshake compatibility. It does not authenticate the peer.
    accept = base64.b64encode(hashlib.sha1(key + GUID, usedforsecurity=False).digest())
    writer.write(b"HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\n"
                 b"Upgrade: websocket\r\nSec-WebSocket-Accept: " + accept + b"\r\n\r\n")
    await writer.drain()


def frame(raw, opcode=1):
    n = len(raw)
    size = bytes([n]) if n < 126 else struct.pack("!BH", 126, n) if n < 65536 else struct.pack("!BQ", 127, n)
    return bytes([128 | opcode]) + size + raw


async def receive(reader, writer):
    data = bytearray()
    first = True
    while True:
        head, size = await reader.readexactly(2)
        op = head & 15
        if head & 112 or not size & 128:
            raise ValueError("unsupported frame")
        n = size & 127
        if n >= 126:
            n = int.from_bytes(await reader.readexactly(2 if n == 126 else 8), "big")
        if n + len(data) > LIMIT or (op >= 8 and (n > 125 or not head & 128)):
            raise ValueError("invalid length")
        mask = await reader.readexactly(4)
        raw = bytes(b ^ mask[i % 4] for i, b in enumerate(await reader.readexactly(n)))
        if op == 8:
            writer.write(frame(raw, 8))
            return None
        if op == 9:
            writer.write(frame(raw, 10))
            continue
        if op == 10:
            continue
        if op != (1 if first else 0):
            raise ValueError("unexpected opcode")
        first = False
        data.extend(raw)
        if head & 128:
            return json.loads(data)


def encoded(msg):
    return json.dumps(msg, separators=(",", ":"), ensure_ascii=False).encode()


async def app_server(*args):
    return await asyncio.create_subprocess_exec(
        "codex", "app-server", "--stdio", *args, limit=LIMIT,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, start_new_session=True)


async def stop(proc):
    if proc and proc.returncode is None:
        try:
            proc.terminate()
            await asyncio.wait_for(proc.wait(), 1)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
        except ProcessLookupError:
            pass


def rating_params():
    return dict(model=LUNA, ephemeral=True, approvalPolicy="never", sandbox="read-only",
                baseInstructions=RULES, developerInstructions=RULES,
                isolatedDynamicTools=True, dynamicTools=[], environments=[])


class Rater:
    """Keep the classifier's threads and notifications off the screen connection."""
    proc = None
    sequence = 0

    def __init__(self):
        self.lock = asyncio.Lock()
        self.efforts = {}

    async def read(self):
        raw = await self.proc.stdout.readline()
        if not raw:
            raise ConnectionError
        return json.loads(raw)

    async def call(self, method, **params):
        self.sequence += 1
        self.proc.stdin.write(encoded(dict(id=self.sequence, method=method, params=params)) + b"\n")
        while True:
            d = await self.read()
            if d.get("id") == self.sequence and "method" not in d:
                return d["result"]

    async def start(self):
        self.proc = await app_server()
        await self.call("initialize", clientInfo=dict(name="letscode_rating", version="1"),
                        capabilities=dict(experimentalApi=True))
        self.proc.stdin.write(b'{"method":"initialized"}\n')

    async def catalog(self):
        await self.start()
        config = (await self.call("config/read"))["config"]
        models = set()
        cursor = None
        while True:
            page = await self.call("model/list", cursor=cursor)
            models.update(m["id"] for m in page["data"] if not m.get("hidden"))
            self.efforts.update({m["id"]: catalog_effort(m) for m in page["data"]
                                 if not m.get("hidden") and "supportedReasoningEfforts" in m})
            cursor = page.get("nextCursor")
            if not cursor:
                return models, config.get("model")

    async def __call__(self, text, answer):
        async with self.lock:
            try:
                if not self.proc or self.proc.returncode is not None:
                    await self.start()
                result = await self.call("thread/start", **rating_params())
                if not result.get("isolatedDynamicTools") or result["model"] != LUNA:
                    raise ValueError("classifier isolation unavailable")
                tid = result["thread"]["id"]
                await self.call("turn/start", threadId=tid, model=LUNA, effort="low", outputSchema=SCHEMA,
                                input=[dict(type="text", text=prompt(text, answer), text_elements=[])])
                reply = ""
                while True:
                    d = await self.read()
                    p = d.get("params") or {}
                    if p.get("threadId") != tid:
                        continue
                    if d["method"] == "item/agentMessage/delta":
                        reply += p["delta"]
                    if d["method"] == "turn/completed":
                        await self.call("thread/unsubscribe", threadId=tid)
                        if p["turn"]["status"] == "completed":
                            return json.loads(reply)["label"]
                        return None
            except (Exception, asyncio.CancelledError):
                if self.proc and self.proc.returncode is None:
                    self.proc.kill()
                self.proc = None
                raise


def configured_effort(args):
    level = None
    for i, arg in enumerate(args):
        if arg == "--":
            break
        if arg in ("-c", "--config"):
            value = "".join(args[i + 1:i + 2])
        elif arg.startswith(("-c", "--config=")):
            value = arg.removeprefix("--config=").removeprefix("-c").lstrip("=")
        else:
            continue
        key, _, raw = value.partition("=")
        if key.strip() == "model_reasoning_effort":
            level = raw.strip().strip(chr(34) + "'")
    return level


def pinned(args):
    """Did the user choose a model, provider or profile? Then nothing is rated or switched."""
    for i, arg in enumerate(args):
        if arg == "--":
            break
        name, _, value = arg.partition("=")
        if name in ("--model", "--oss", "--local-provider", "--profile") or re.match("-[mp]", arg):
            return True
        if arg in ("-c", "--config"):
            value = "".join(args[i + 1:i + 2])
        elif arg.startswith("-c"):
            value = arg[2:]
        elif name != "--config":
            continue
        if re.match(r"\s*=?\s*(model|model_provider|model_providers\..*|oss_provider|profile)\s*=", value):
            return True
    return False


async def bridge(reader, writer, proc, router):
    async def client():
        while True:
            msg = await receive(reader, writer)
            if msg is None:
                return
            router.client(msg)
            await proc.stdin.drain()

    async def server():
        while True:
            line = await proc.stdout.readline()
            if not line:
                raise ConnectionError
            router.server(json.loads(line))
            await writer.drain()

    # Ends quietly only when the screen says goodbye; every other ending raises.
    tasks = [asyncio.create_task(client()), asyncio.create_task(server())]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        (tasks[0] if tasks[0] in done else tasks[1]).result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def launch(folder, args, recovery):
    future = asyncio.get_running_loop().create_future()

    def connected(reader, writer):
        if future.done():
            writer.close()
        else:
            future.set_result((reader, writer))

    socket = str(folder / "rpc")
    listener = await asyncio.start_unix_server(connected, path=socket)
    rater = Rater()
    screen = proc = writer = router = None
    try:
        try:
            models, configured = await asyncio.wait_for(rater.catalog(), 5)
        except Exception:
            await stop(rater.proc)
            rater.proc = None
            models, configured = set(), None
        proc = await app_server(*helper_args(folder, models, configured))
        screen = await asyncio.create_subprocess_exec("codex", "--remote", "unix://" + socket, *args)
        # A dead server or an incompatible CLI must not strand the screen.
        exits = [asyncio.create_task(child.wait()) for child in (proc, screen)]
        try:
            done, _ = await asyncio.wait([future, *exits], timeout=10,
                                         return_when=asyncio.FIRST_COMPLETED)
            if exits[1] in done and exits[1].result() == 0:
                return 0
            if future not in done or any(task in done for task in exits):
                raise ConnectionError
            reader, writer = future.result()
        finally:
            for task in exits:
                task.cancel()
            await asyncio.gather(*exits, return_exceptions=True)
        listener.close()
        await asyncio.wait_for(handshake(reader, writer), 5)
        home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        mentor = Path(os.environ.get("MENTOR_STATE_DIR") or home / "mentor-state/sessions")
        router = Router(folder, mentor, rater,
                        lambda msg: proc.stdin.write(encoded(msg) + b"\n"),
                        lambda msg: writer.write(frame(encoded(msg))))
        router.efforts.update(rater.efforts)
        router.fixed_effort = configured_effort(args)
        router.models, router.configured, router.pinned = models, configured, pinned(args)
        try:
            await bridge(reader, writer, proc, router)
            code = await screen.wait()  # Closing takes seconds; reopening Codex here would undo a quit.
            if router.main:
                print("To continue this chat, run:  letscode codex resume " + router.main)
            return code
        except (asyncio.IncompleteReadError, BrokenPipeError, ConnectionResetError):
            pass
        code = await asyncio.wait_for(screen.wait(), 2)
        if code or proc.returncode is not None:
            raise ConnectionError
        return code
    finally:
        listener.close()
        if router:
            recovery["thread"] = router.main
            for c in router.chats.values():
                if c.rating:
                    c.rating.cancel()
        if writer:
            writer.close()
        await asyncio.gather(stop(screen), stop(proc), stop(rater.proc))


async def supervise(args, recovery):
    task = asyncio.current_task()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGHUP):
        loop.add_signal_handler(sig, task.cancel)
    folder = Path(tempfile.gettempdir()) / f"letscode-{os.getuid()}-{os.getpid()}"
    folder.mkdir(mode=0o700)
    try:
        return await launch(folder, args, recovery)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    saved = termios.tcgetattr(0)
    recovery = {}
    try:
        sys.exit(asyncio.run(supervise(args, recovery)))
    except (KeyboardInterrupt, asyncio.CancelledError):
        termios.tcsetattr(0, termios.TCSANOW, saved)
        sys.exit(130)
    except Exception:
        termios.tcsetattr(0, termios.TCSANOW, saved)
        if recovery.get("thread"):
            if any(arg.startswith("-") and arg not in ("--last", "--all") for arg in args):
                # Reopening without options such as --sandbox could allow more than the user chose.
                print("letscode: the connection to Codex was lost. To continue with your options, run:  "
                      "letscode codex resume " + recovery["thread"] + " [options]", file=sys.stderr)
                sys.exit(1)
            args = ["resume", recovery["thread"]]
        print("letscode: automatic routing unavailable, opening normal Codex.", file=sys.stderr)
        os.execvp("codex", ["codex", *args])
