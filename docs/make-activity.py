#!/usr/bin/env python3
"""Draw docs/activity.svg with the real activity view and sample data. Run: python3 docs/make-activity.py"""
import os
from pathlib import Path
import re
import sys
import time
from html import escape

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "extras"))
import board  # noqa: E402
from terminal_view import INK, cells  # noqa: E402

COLS, ROWS, CELL, LINE = 100, 24, 10, 22
NOW = 14 * 3600 + 32 * 60 + 8  # 14:32:08 UTC
installer = (ROOT / "install.sh").read_text()
THEME = {slot: re.search(rf'"{name}": "(#\w+)"', installer)[1] for slot, name in ((0, "background"), (7, "foreground"))}

DIFF = """diff --git a/parser.py b/parser.py
--- a/parser.py
+++ b/parser.py
@@ -14,4 +14,6 @@
 def read_rows(lines):
     for line in lines:
-        yield line.split(",")
+        if not line.strip():
+            continue
+        yield line.rstrip().split(",")
 
diff --git a/tests/test_parser.py b/tests/test_parser.py
--- a/tests/test_parser.py
+++ b/tests/test_parser.py
@@ -22,1 +22,4 @@
 
+def test_blank_lines():
+    rows = read_rows(["one,two", "", "  "])
+    assert list(rows) == [["one", "two"]]"""


def style(line):
    if line.startswith(("diff --git", "@@", "+++ ", "--- ")):
        return "title"
    return {"+": "good", "-": "bad"}.get(line[:1], "plain")


def task(name, state, note, minutes=0):
    return dict(name=name, state=state, note=note, updated=NOW - minutes * 60, tree="ledger")


def helper(label, minutes):
    return dict(label=label, isWorking=True, status="running", startedAt=(NOW - minutes * 60) * 1000, activity=NOW * 1000)


def color(index):
    if index in THEME:
        return THEME[index]
    if index >= 232:
        return "#" + f"{8 + 10 * (index - 232):02x}" * 3
    index -= 16
    return "#" + "".join(f"{55 + 40 * n if n else 0:02x}" for n in (index // 36, index // 6 % 6, index % 6))


class Screen:
    """Records what the view draws on its first frame, then quits."""

    def __init__(self):
        self.runs = []

    def getmaxyx(self):
        return ROWS, COLS + 2

    def addstr(self, y, x, text, role):
        self.runs.append((y, x, text, role or "plain"))

    def getch(self):
        return ord("q")

    def __getattr__(self, name):
        return lambda *args: None


os.environ["TZ"] = "UTC"
time.tzset()
time.time = lambda: NOW
board.palette = lambda: {role: role for role in INK}
board.changes = lambda path: [(line, style(line)) for line in DIFF.splitlines()]
board.records = lambda path, history: [
    task("csv-parser", "running", "", 5),
    task("api-spec", "waiting", "Confirm delimiter"),
    task("parser-tests", "review", "3 cases"),
    task("fixtures", "completed", "New files"),
]
screen = Screen()
board.monitor(screen, ["ledger"], lambda: dict(agents=[helper("Sol · builder", 3), helper("Luna · explorer", 1)]))

out = [
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {(COLS + 2) * CELL} {ROWS * LINE + 20}" role="img" aria-labelledby="name description">',
    '<title id="name">Letscode activity example</title><desc id="description">Three columns show running, waiting and reviewed work. A numbered diff shows a parser skipping blank rows with a regression test.</desc>',
    f'<rect width="100%" height="100%" fill="{THEME[0]}"/>',
    '<g font-family="FiraCode Nerd Font,Fira Code,DejaVu Sans Mono,monospace" font-size="16" xml:space="preserve">',
]
for y, x, text, role in screen.runs:
    fg, bg, _ = INK[role]
    top = 10 + y * LINE
    if bg:
        out.append(f'<rect x="{x * CELL}" y="{top}" width="{cells(text) * CELL}" height="{LINE}" fill="{color(bg)}"/>')
    x += len(text) - len(text.lstrip())
    text = text.strip()
    if text:
        # Fixed widths keep the columns aligned whatever monospace font the reader has.
        out.append(f'<text x="{x * CELL}" y="{top + 16}" textLength="{cells(text) * CELL}" lengthAdjust="spacingAndGlyphs" fill="{color(fg)}">{escape(text, quote=False)}</text>')
out.append("</g></svg>")
(ROOT / "docs/activity.svg").write_text("\n".join(out) + "\n")
