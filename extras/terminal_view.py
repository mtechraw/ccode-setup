"""Cell-aware rows shared by the activity view and both model panes."""

import curses
import os
import re
import time
import unicodedata

# Use palette slots 7 and 0 for normal text and its background so the terminal theme applies.
# xterm 256 foreground, background, eight-colour fallback.
INK = {
    "plain": (7, 0, 7),
    "dim": (245, 0, 7),
    "rule": (240, 0, 7),
    "blue": (75, 0, 4),
    "purple": (141, 0, 5),
    "title": (51, 0, 6),
    "good": (114, 0, 2),
    "bad": (203, 0, 1),
    "warn": (222, 0, 3),
    "add": (229, 22, 2),
    "del": (229, 52, 1),
    "code": (229, 0, 3),
}
BOLD = {"blue", "purple", "title", "warn"}
for base in ("add", "del", "code"):
    for token, color, simple in (
        ("key", 154, 2),
        ("literal", 177, 5),
        ("comment", 108, 6),
        ("number", 246, 7),
    ):
        INK[base + token] = color, INK[base][1], simple


def palette():
    result = {}
    for pair, (name, (fg, bg, fallback)) in enumerate(INK.items(), 1):
        style = curses.A_BOLD if name in BOLD else 0
        if curses.has_colors() and pair < curses.COLOR_PAIRS:
            try:
                curses.init_pair(
                    pair, fg if curses.COLORS >= 256 else fallback, bg if curses.COLORS >= 256 else 0
                )
                style |= curses.color_pair(pair)
            except curses.error:
                pass
        result[name] = style
    return result


def cells(text):
    return sum(
        0
        if unicodedata.category(c) in ("Mn", "Me", "Cf")
        else 2
        if unicodedata.east_asian_width(c) in "WF"
        else 1
        for c in text
    )


def clean(text):
    return "".join(c if c.isprintable() else " " for c in str(text))


def clip(text, width):
    if width < 1:
        return ""
    text = clean(text)
    if cells(text) <= width:
        return text
    left = width - 1
    for i, char in enumerate(text):
        left -= cells(char)
        if left < 0:
            return text[:i] + "…"
    return text


def draw(screen, y, row, width, colors):
    x = 0
    for text, role in row:
        if x >= width:
            break
        part = clip(text, width - x)
        try:
            screen.addstr(y, x + 1, part, colors.get(role, 0))
        except curses.error:
            pass
        x += cells(part)


def ansi(row):
    parts = []
    for text, role in row:
        fg, bg, _ = INK[role]
        parts.append(f"\x1b[0;38;5;{fg};48;5;{bg}m{clean(text)}")
    return "".join(parts) + "\x1b[0m"


def section(label, color, count):
    return [("● " + label, color), (f" ({count})", "dim")]


def entry(mark, label, tail, width, color):
    if len(tail) + 10 > width:
        tail = ""
    label = clip(label, width - 3 - len(tail))
    return [
        (mark + " ", color),
        (label, "plain"),
        (" " * max(0, width - 2 - cells(label) - len(tail)) + tail, "dim"),
    ]


def columns(groups, width):
    """Align compact lists on wide screens. Stack the same lists in a sidebar."""
    if width < 82:
        return [row for group in groups for row in group(width)]
    narrow = (width - 6) * 3 // 10
    widths = [narrow, narrow, width - 6 - 2 * narrow]
    lists = [build(size) for build, size in zip(groups, widths)]
    rows = []
    for index in range(max(map(len, lists))):
        line = []
        for items, size in zip(lists, widths):
            if line:
                line.append((" │ ", "rule"))
            parts = items[index] if index < len(items) else []
            line.extend(parts)
            line.append((" " * max(0, size - sum(cells(s) for s, _ in parts)), "plain"))
        rows.append(line)
    return rows


def summary(projects, data, width, now, stale):
    groups = [[], [], []]
    for agent in data.get("agents") or []:
        if not isinstance(agent, dict):
            continue
        working = agent.get("isWorking")
        state = agent.get("status", "idle")
        quiet = working and now - agent.get("activity", now * 1000) / 1000 >= stale
        label = agent.get("label") or agent.get("model", "Helper")
        elapsed = max(0, int((now - agent.get("startedAt", now * 1000) / 1000) / 60))
        if working:
            groups[0].append(("○" if quiet else "●", label, f"{elapsed}m", "warn" if quiet else "blue"))
        elif state in ("failed", "killed", "interrupted"):
            groups[2].append(("×", label, state, "bad"))
        elif state == "completed":
            groups[2].append(("✓", label, "done", "good"))
    for path, tasks in projects:
        prefix = os.path.basename(path) + "/" if len(projects) > 1 else ""
        for task in tasks:
            name = prefix + task["name"]
            state = task["state"]
            age = max(0, now - task["updated"])
            if state == "running":
                groups[0].append(
                    (
                        "○" if age >= stale else "●",
                        name,
                        f"{int(age / 60)}m",
                        "warn" if age >= stale else "blue",
                    )
                )
            elif state == "waiting":
                groups[1].append(("○", name + "  " + task["note"], "", "warn"))
            else:
                mark, color = {"review": ("◦", "purple"), "completed": ("✓", "good"), "failed": ("×", "bad")}[
                    state
                ]
                groups[2].append((mark, name + "  " + task["note"], state, color))

    def build(index, title, tone):
        def group(size):
            items = groups[index]
            lines = [section(title, tone, len(items))]
            for mark, label, tail, color in items:
                lines.append(entry(mark, label, tail, size, color))
            return lines

        return group

    return columns(
        [build(0, "Running", "blue"), build(1, "Waiting", "warn"), build(2, "Review & results", "purple")],
        width,
    )


HUNK = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")
TOKEN = re.compile(
    r"""(?P<comment>\#.*|//.*)|(?P<literal>"[^"]*"|'[^']*'|\b\d+(?:\.\d+)?\b)|"""
    r"(?P<key>\b(?:def|class|function|const|let|var|return|import|from|if|else|for|while|try|except|catch|async|await|export|public|private|fn|struct)\b|[\w.-]+(?=\s*:))"
)


def highlight(text, base):
    part = 0
    for match in TOKEN.finditer(text):
        if match.start() > part:
            yield text[part : match.start()], base
        yield match[0], base + match.lastgroup
        part = match.end()
    if part < len(text):
        yield text[part:], base


def diff_rows(diff, width, wrap=True):
    """Render a compact file header and a single line-number gutter for each hunk."""
    old = new = 0
    in_hunk = False
    for index, (text, role) in enumerate(diff):
        if text.startswith("diff --git "):
            in_hunk = False
            path = text.partition(" b/")[2] or text[11:]
            yield [("─" * width, "rule")]
            yield [("file  ", "title"), (clip(path, width - 6), "plain")]
        elif match := HUNK.match(text):
            old, new = map(int, match.groups())
            in_hunk = True
            if not index or diff[index - 1][0].startswith("+++ "):
                continue
            yield [(clip("  ···  " + text[match.end() :].strip(), width), "dim")]
        elif not in_hunk and text.startswith(("index ", "--- ", "+++ ")):
            continue
        elif in_hunk and text.startswith(("+", "-", " ")):
            sign = text[0]
            base = {"+": "add", "-": "del", " ": "code"}[sign]
            gutter = f"{old if sign == '-' else new:>4} {sign} "
            old += sign != "+"
            new += sign != "-"
            body = clean(text[1:2001].expandtabs(4))
            if width <= len(gutter) + 2:
                gutter = sign if width >= 2 else ""
            room = max(1, width - len(gutter))
            while True:
                chunk = (
                    clip(body[: room + 1], room)
                    if len(body) > room and room >= 2 and wrap
                    else clip(body, room)
                )
                if wrap and chunk != body and room >= 2:
                    # Consume full cells, including a wide first character in a two-cell column.
                    end = 0
                    remaining = room
                    for char in body:
                        remaining -= cells(char)
                        if remaining < 0:
                            break
                        end += 1
                    chunk, body = body[:end], body[end:]
                else:
                    body = ""
                yield [
                    (gutter, base + "number"),
                    *highlight(chunk, base),
                    (" " * (room - cells(chunk)), base),
                ]
                if not body:
                    break
                gutter = " " * len(gutter)
        else:
            yield [(clip(text, width), "dim" if role == "plain" else role)]


def stream(path, diff, width, stamp, wrap=True):
    added = sum(role == "good" for _, role in diff)
    removed = sum(role == "bad" for _, role in diff)
    totals = [(f"  +{added}", "good"), (f" -{removed}", "bad")] if added or removed else []
    prefix = "LIVE CHANGES" if width >= 32 else "DIFF"
    when = time.strftime("%H:%M:%S", time.localtime(stamp))
    room = width - len(prefix) - sum(len(s) for s, _ in totals) - 2
    repo = os.path.basename(path) or path
    if room >= cells(repo) + 10:
        repo = when + "  " + repo
    yield [(prefix, "title"), ("  " + clip(repo, room), "dim"), *totals]
    yield from diff_rows(diff, width, wrap)
