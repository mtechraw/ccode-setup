"""A read-only board, opened on demand in either model pane."""

import curses
import os
import re
import select
import subprocess
import textwrap
import time
from datetime import datetime
from itertools import islice

from team import STATES, records
from terminal_view import clip, draw, palette, stream, summary


def duration(seconds):
    minutes, seconds = divmod(max(0, int(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02}m" if hours else f"{minutes}m {seconds:02}s"


def countdown(value):
    try:
        if isinstance(value, str):
            value = datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()  # noqa: FURB162  Python 3.9 needs an explicit UTC offset.
        return duration(value - time.time())
    except (ValueError, TypeError, OverflowError, OSError):
        return "—"


def changes(directory):
    # Limit what reaches the terminal, even for generated files.
    command = [
        "git",
        "--no-optional-locks",
        "diff",
        "--no-color",
        "--no-ext-diff",
        "--no-textconv",
        "--unified=2",
        "HEAD",
        "--",
    ]
    try:
        with subprocess.Popen(
            command, cwd=directory, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        ) as proc:
            raw = bytearray()
            deadline = time.monotonic() + 2
            while len(raw) <= 65536:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not select.select([proc.stdout], [], [], remaining)[0]:
                    proc.kill()
                    return [("Diff timed out. Retrying…", "warn")]
                block = os.read(proc.stdout.fileno(), 8192)
                if not block:
                    break
                raw.extend(block)
            if len(raw) > 65536:
                proc.kill()
                raw = raw[:65536] + b"\n... diff truncated"
            elif proc.wait():
                return [("Git diff unavailable. Check the repository and HEAD.", "warn")]
    except OSError:
        return [("Cannot open repository", "warn")]
    lines = []
    for line in raw.decode(errors="replace").splitlines():
        style = "plain"
        if line.startswith(("diff --git", "@@", "+++ ", "--- ")):
            style = "title"
        elif line.startswith("+"):
            style = "good"
        elif line.startswith("-"):
            style = "bad"
        lines.append((line, style))
    return lines or [("No tracked changes against HEAD", "plain")]


def meters(data):
    context = data.get("context") or {}
    used, size = context.get("tokens"), context.get("window")
    if isinstance(used, int) and size:
        ratio = min(1, max(0, used / size))
        n = round(16 * ratio)
        yield "Context " + "━" * n + "·" * (16 - n) + f" {ratio:.0%}", "title"
        yield f"{max(0, size - used):,} tokens remaining", "plain"
    elif isinstance(size, int) and size > 0:
        yield f"Context window · {size:,} tokens", "title"
        yield "Context usage not reported yet", "dim"
    for limit in data.get("limits", []):
        name = {"five_hour": "5h", "seven_day": "7d"}.get(limit["kind"], limit["kind"])
        yield f"{name}  {limit['percentUsed']}% used · resets in {countdown(limit.get('resetsAt'))}", "plain"
    if data.get("loadedUntil", 0) > time.time():
        yield f"Routing cache estimate · {countdown(data['loadedUntil'])}", "warn"
    # Claude reports session totals separately from current context usage.
    tokens = data.get("tokens")
    if isinstance(tokens, dict):
        counts = [(model, n) for model, n in tokens.items() if isinstance(n, int)]
        if counts:
            yield f"Session tokens · {sum(n for _, n in counts):,}", "title"
            for model, count in sorted(counts, key=lambda item: -item[1]):
                yield f"{model}  {count:,}", "plain"
        else:
            yield "Waiting for Claude to report model usage", "dim"


def tasks(items, now, stale):
    for state in STATES:
        group = [t for t in items if t.get("state") == state]
        if not group:
            continue
        yield f"{'In review' if state == 'review' else state.title()} · {len(group)}", "title"
        for task in group:
            yield task["name"], "bad" if state == "failed" else "good"
            if task.get("goal"):
                yield task["goal"], "plain"
                yield f"Scope {task['scope']} · Check {task['check']}", "plain"
            if task.get("history"):
                for entry in task["history"]:
                    yield entry, "plain"
            elif task.get("note"):
                yield task["note"], "plain"
            quiet = now - task["updated"]
            if state == "running" and quiet >= stale:
                yield f"No update for {duration(quiet)}", "warn"


def agents(data, now, stale):
    for agent in data.get("agents", []):
        state = agent.get("status") or ("running" if agent.get("isWorking") else "finished")
        yield f"{agent['model']} · {state}", "title"
        yield agent.get("label") or agent.get("id", "Helper"), "plain"
        end = (agent.get("endedAt") or now * 1000) / 1000
        start = agent.get("startedAt", end * 1000) / 1000
        details = [duration(end - start)]
        if agent.get("effort"):
            details.append(str(agent["effort"]))
        if agent.get("tokens") is not None:
            details.append(f"{agent['tokens']:,} tokens")
        yield " · ".join(details), "plain"
        quiet = now - agent.get("activity", start * 1000) / 1000
        if agent.get("isWorking") and quiet >= stale:
            yield f"No reported activity for {duration(quiet)}", "warn"


def show_diff(tab, history):
    if os.getenv("LETSCODE_PRIVACY") == "1":
        return False
    return tab == 1 or (tab == 0 and not history and os.getenv("LETSCODE_NO_PREVIEW") != "1")


class Preview:
    """Short Git stream below the models. Never used when the user hides it."""

    def __init__(self):
        self.refresh = 0
        self.path = None
        self.diff = None

    def rows(self, path, width, height):
        if height < 4 or width < 22 or not path or not show_diff(0, False):
            return []
        now = time.time()
        if path != self.path or now >= self.refresh:
            diff = changes(path)
            if path != self.path or diff != self.diff:
                self.stamp = now
                self.path, self.diff = path, diff
            self.refresh = now + 2
        if self.diff[0][1] == "warn":
            return []
        return list(islice(stream(path, self.diff, width, self.stamp, False), height))


def detail_rows(lines, width, wrapped):
    for value, role in lines:
        text = "".join(c if c.isprintable() else " " for c in str(value))
        if role == "title":
            yield [("● " + text, "blue")]
        else:
            for part in (textwrap.wrap(text, max(1, width - 2)) if wrapped else [text]) or [""]:
                yield [("  " + part, role)]


def monitor(screen, directories, snapshot=dict, alive=lambda: True):
    if os.getenv("LETSCODE_PRIVACY") == "1":
        raise SystemExit("Activity hidden by LETSCODE_PRIVACY.")
    screen.keypad(True)
    screen.timeout(250)
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    colors = palette()
    tab = offset = selected = refresh = 0
    colored = wrapped = True
    history = False
    tabs = ("Tasks", "Diff", "Agents", "Usage", "Settings")
    minutes = os.getenv("LETSCODE_STALE_MINUTES", "")
    stale = int(minutes) if re.fullmatch("[1-9][0-9]{0,3}", minutes) else 10
    cached = None
    diff = []
    stamp = time.time()
    while alive():
        now = time.time()
        data = snapshot() or {}
        if now >= refresh:
            projects = [(path, records(path, history)) for path in directories]
            trees = [t["tree"] for _, items in projects for t in items if not t.get("removed")]
            paths = list(dict.fromkeys([*directories, *trees]))
            selected %= len(paths)
            path = paths[selected]
            if show_diff(tab, history):
                latest = changes(path)
                if latest != diff or cached is None or cached[0] != path:
                    diff, stamp, cached = latest, now, None
            refresh = now + 2
        height, width = screen.getmaxyx()
        width = max(1, width - 2)
        screen.erase()
        ink = colors if colored else {}
        screen.bkgd(" ", ink.get("plain", 0))
        page = max(1, height - 2)
        if tab == 0 and not history:
            rows = summary(projects, data, width, now, stale * 60)
            if not any(items for _, items in projects):
                rows.append([("  letscode team start --help", "dim")])
            rows.append([])
        elif tab == 1:
            rows = [
                [("● Diff ", "blue"), (f"  [ ] repository {selected + 1}/{len(paths)}", "dim")],
                [(clip(path, width), "dim")],
            ]
        else:
            lines = []
            if tab == 0:
                for directory, items in projects:
                    lines.append((directory, "purple"))
                    lines.extend(tasks(items, now, stale * 60))
                    if not items:
                        lines.append(("No named tasks", "dim"))
                lines.extend(agents(data, now, stale * 60))
            elif tab == 2:
                lines = list(agents(data, now, stale * 60))
            elif tab == 3:
                lines = list(meters(data))
            else:
                lines = [
                    (f"c    Colour              {'on' if colored else 'off'}", "plain"),
                    (f"w    Wrap lines          {'on' if wrapped else 'off'}", "plain"),
                    (f"+/-  Quiet threshold     {stale} min", "plain"),
                    ("Navigation", "title"),
                    ("Tab or 1–5   Change view", "plain"),
                    ("↑ ↓ PgUp PgDn   Scroll", "plain"),
                    ("[ ]   Switch repository", "plain"),
                    ("p   Task details and progress", "plain"),
                    ("q   Return", "plain"),
                ]
            rows = [[("● " + ("Task progress" if tab == 0 else tabs[tab]), "purple")], []]
            rows.extend(detail_rows(lines or [("No session data available", "dim")], width, wrapped))
        if show_diff(tab, history):
            if cached != (path, width, wrapped):
                diff_view = list(stream(path, diff, width, stamp, wrapped))
                cached = (path, width, wrapped)
            rows.extend(diff_view)
        offset = min(max(offset, 0), max(0, len(rows) - page))
        for y, row in enumerate(rows[offset : offset + page]):
            draw(screen, y, row, width, ink)
        links = [(f"{i + 1} {name}  ", "blue" if tab == i else "dim") for i, name in enumerate(tabs)]
        if width < sum(len(s) for s, _ in links):
            links = [(f"{tab + 1} {tabs[tab]}  ", "blue"), ("1–5 views  ", "dim")]
        if tab == 0:
            links.append(("p summary  " if history else "p details  ", "purple"))
        if len(rows) > page:
            links.append((f"↑↓ {offset + 1}/{len(rows)}  ", "dim"))
        links.append(("q back", "dim"))
        draw(screen, height - 1, links, width, ink)
        key = screen.getch()
        if key in (27, ord("q")):
            return
        if ord("1") <= key <= ord("5"):
            tab = key - ord("1")
            offset = refresh = 0
        elif key in (9, curses.KEY_RIGHT, curses.KEY_LEFT):
            tab = (tab + (-1 if key == curses.KEY_LEFT else 1)) % len(tabs)
            offset = refresh = 0
        elif tab == 0 and key == ord("p"):
            history = not history
            refresh = offset = 0
        elif tab in (0, 1) and key in (ord("["), ord("]")):
            selected = (selected + (1 if key == ord("]") else -1)) % len(paths)
            refresh = offset = 0
        elif tab == 4 and key == ord("c"):
            colored = not colored
        elif tab == 4 and key == ord("w"):
            wrapped = not wrapped
        elif tab == 4 and key in (ord("+"), ord("-")):
            stale = max(1, stale + (1 if key == ord("+") else -1))
        else:
            offset += {
                curses.KEY_DOWN: 1,
                curses.KEY_UP: -1,
                curses.KEY_NPAGE: page,
                curses.KEY_PPAGE: -page,
            }.get(key, 0)
