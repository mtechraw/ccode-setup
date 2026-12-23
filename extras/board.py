"""A read-only board, opened on demand in either model pane."""

import curses
import os
import re
import select
import subprocess
import textwrap
import time
from datetime import datetime

from team import STATES, records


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
    for limit in data.get("limits", []):
        name = {"five_hour": "5h", "seven_day": "7d"}.get(limit["kind"], limit["kind"])
        yield f"{name}  {limit['percentUsed']}% used · resets in {countdown(limit.get('resetsAt'))}", "plain"
    if data.get("loadedUntil", 0) > time.time():
        yield f"Routing cache estimate · {countdown(data['loadedUntil'])}", "warn"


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


KEYWORDS = re.compile(
    r"\b(?:def|class|function|const|let|var|return|import|from|if|else|for|while|try|except|catch|async|await|export|public|private|fn|struct)\b"
)


def monitor(screen, directories, snapshot=dict, alive=lambda: True):
    screen.keypad(True)
    screen.timeout(250)
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    colors = {"plain": 0, "title": curses.A_BOLD, "good": 0, "bad": curses.A_BOLD, "warn": curses.A_BOLD}
    if curses.has_colors():
        try:
            curses.use_default_colors()
            background = -1
        except curses.error:
            background = curses.COLOR_BLACK
        for i, key in enumerate(("title", "good", "bad", "warn"), 1):
            curses.init_pair(i, {"title": 6, "good": 2, "bad": 1, "warn": 3}[key], background)
            colors[key] |= curses.color_pair(i)
    tab = offset = selected = refresh = 0
    colored = True
    wrapped = True
    history = False
    tabs = ("Tasks", "Diff", "Agents", "Usage", "Settings")
    minutes = os.getenv("LETSCODE_STALE_MINUTES", "")
    stale = int(minutes) if re.fullmatch("[1-9][0-9]{0,3}", minutes) else 10
    while alive():
        now = time.time()
        data = snapshot() or {}
        if now >= refresh:
            projects = [(path, records(path, history)) for path in directories]
            paths = list(
                dict.fromkeys(
                    [
                        *directories,
                        *(
                            t["tree"]
                            for _, items in projects
                            for t in items
                            if t.get("tree") and not t.get("removed")
                        ),
                    ]
                )
            )
            selected %= len(paths)
            diff = changes(paths[selected]) if tab == 1 else []
            refresh = now + 2
        height, width = screen.getmaxyx()
        width = max(1, width - 1)
        screen.erase()

        def put(row, text, style="plain", width=width, colored=colored):
            try:
                screen.addnstr(row, 0, text, width, colors[style] if colored else 0)
            except curses.error:
                pass

        title = "  ".join(f"{n + 1} {t}" for n, t in enumerate(tabs))
        put(0, title if len(title) <= width else f"{tab + 1} {tabs[tab]}   1–5 tabs", "title")
        lines = []
        if tab == 0:
            lines.append(("p  Hide progress" if history else "p  Show recent progress", "warn"))
            for path, items in projects:
                lines.append((path, "title"))
                lines.extend(tasks(items, now, stale))
                if not items:
                    lines.append(("Start with letscode team start --help", "plain"))
            lines.extend(agents(data, now, stale))
        elif tab == 1:
            lines = [
                (f"[ / ] repository {selected + 1}/{len(paths)}", "warn"),
                (paths[selected], "title"),
                *diff,
            ]
        elif tab == 2:
            lines = list(agents(data, now, stale))
        elif tab == 3:
            lines = list(meters(data))
        else:
            lines = [
                (f"c   Colour {'on' if colored else 'off'}", "title"),
                (f"w   Wrap lines {'on' if wrapped else 'off'}", "title"),
                (f"+/- Quiet threshold {stale} min", "title"),
                ("Tab or 1–5  Change view", "plain"),
                ("↑ ↓ PgUp PgDn  Scroll", "plain"),
                ("[ ]  Switch diff repository", "plain"),
                ("q  Return", "plain"),
            ]
        rows = []
        for value, role in lines or [("No session data available", "plain")]:
            clean = "".join(c if c.isprintable() else " " for c in str(value))
            parts = (
                textwrap.wrap(clean[:2000], width, replace_whitespace=False, drop_whitespace=False)
                if wrapped
                else [clean]
            )
            rows.extend((part, role) for part in parts or [""])
        page = max(1, height - 3)
        offset = min(max(offset, 0), max(0, len(rows) - page))
        for row, (content, role) in enumerate(rows[offset : offset + page], 2):
            put(row, content, role)
            if tab == 1 and role in ("good", "bad") and content.isascii():
                for word in KEYWORDS.finditer(content[:width]):
                    try:
                        screen.chgat(
                            row, word.start(), len(word[0]), curses.A_BOLD | (colors[role] if colored else 0)
                        )
                    except curses.error:
                        break
        put(height - 1, f"{tabs[tab]}  ↑↓ scroll  q back  {offset + 1}/{len(rows)}", "warn")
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
        elif tab == 1 and key in (ord("["), ord("]")):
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
