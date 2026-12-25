"""Local task records shared by the launcher and terminal dashboards."""

import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
import time
import tempfile
from pathlib import Path

STATES = ("running", "waiting", "review", "completed", "failed")
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}")


def git(directory, *args):
    result = subprocess.run(
        ["git", "--no-optional-locks", *args],
        cwd=directory,
        check=False,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=15,
    )
    if result.returncode:
        raise ValueError(result.stderr.strip() or "Git command failed")
    return result.stdout.rstrip("\n")


def storage(directory):
    common = git(directory, "rev-parse", "--git-common-dir")
    return (Path(directory) / common).resolve() / "letscode" / "tasks"


def records(directory, history=False):
    try:
        folder = storage(directory)
    except (ValueError, OSError, subprocess.TimeoutExpired):
        return []
    items = []
    for path in sorted(folder.glob("*/task.json")):
        try:
            item = json.loads(path.read_text())
            required = ("goal", "scope", "check", "tree", "note")
            if (
                not isinstance(item, dict)
                or item.get("state") not in STATES
                or not NAME.fullmatch(path.parent.name)
                or not isinstance(item.get("updated"), (float, int))
                or not all(isinstance(item.get(k), str) for k in required)
            ):
                continue
            if history:
                with (path.parent / "PROGRESS.md").open("rb") as stream:
                    stream.seek(max(0, stream.seek(0, 2) - 8192))
                    item["history"] = stream.read().decode(errors="replace").splitlines()[-12:]
            items.append(dict(item, name=path.parent.name))
        except (ValueError, OSError):
            continue
    return items


def save(folder, task, note):
    task["updated"] = time.time()
    task["note"] = note
    with tempfile.NamedTemporaryFile("w", dir=folder, delete=False) as tmp:
        json.dump(task, tmp)
    os.replace(tmp.name, folder / "task.json")
    fd = os.open(folder / "PROGRESS.md", os.O_APPEND | os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a") as log:
        log.write(f"- {time.strftime('%Y-%m-%d %H:%M:%S')} [{task['state']}] {note}\n")


def execute(args):
    if args.action == "list":
        for task in records("."):
            print(task["name"], task["state"], task["note"], sep="  ")
        return
    if not NAME.fullmatch(args.name):
        raise ValueError("Use a short task name with letters, digits, underscores or dashes.")
    base = storage(".")
    folder = base / args.name
    branch = f"letscode/{args.name}"
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (base / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if args.action == "start":
            if folder.exists():
                raise ValueError("Task name already used")
            root = Path(git(".", "rev-parse", "--show-toplevel"))
            tree = root.parent / f"{root.name}-letscode-{args.name}"
            if tree.exists() or tree.is_symlink():
                raise ValueError(f"Path already exists: {tree}")
            git(".", "worktree", "add", "-b", branch, str(tree), "HEAD")
            folder.mkdir(mode=0o700)
            task = {
                "state": "running",
                "tree": str(tree),
                "goal": args.goal,
                "scope": args.scope,
                "check": args.check,
                "started": time.time(),
            }
            save(folder, task, "Worktree created")
            print(f"Worktree: {tree}\nBranch: {branch}\nProgress: {folder / 'PROGRESS.md'}")
            return
        task = json.loads((folder / "task.json").read_text())
        if args.action == "show":
            print(task["tree"])
            print(f"{task['goal']} | Scope: {task['scope']} | Verify: {task['check']}")
            print((folder / "PROGRESS.md").read_text(), end="")
        elif args.action in ("open", "clean"):
            if task.get("removed"):
                raise ValueError("Task retired")
            if args.action == "clean" and task["state"] != "completed":
                raise ValueError("Only completed worktrees can be retired.")
            tree = Path(task["tree"])
            if (
                storage(tree) != base
                or Path(git(tree, "rev-parse", "--show-toplevel")) != tree
                or git(tree, "branch", "--show-current") != branch
            ):
                raise ValueError("Worktree identity changed")
            if args.action == "open":
                launcher = Path(__file__).resolve().with_name("letscode")
                os.chdir(tree)
                # The descriptor is close-on-exec. Other panes can update the task during the chat.
                os.execl(launcher, str(launcher), args.client)
            if git(tree, "status", "--porcelain", "--ignored", "--untracked-files=all"):
                raise ValueError("Worktree contains changes, untracked or ignored files")
            git(".", "worktree", "remove", str(tree))
            task["removed"] = True
            save(folder, task, "Worktree retired. Branch retained.")
        elif task.get("removed"):
            raise ValueError("Task retired")
        else:
            if args.action == "update":
                task["state"] = args.state
            save(folder, task, args.note)


def main():
    parser = argparse.ArgumentParser(prog="letscode team")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("list")
    for action in ("start", "open", "show", "update", "note", "clean"):
        sub = commands.add_parser(action)
        sub.add_argument("name")
        if action == "open":
            sub.add_argument("client", choices=("codex", "claude"))
        if action == "start":
            sub.add_argument("goal")
            sub.add_argument("--scope", required=True)
            sub.add_argument("--check", required=True)
        if action == "update":
            sub.add_argument("state", choices=STATES)
        if action in ("note", "update"):
            sub.add_argument("note")
    try:
        execute(parser.parse_args())
    except (ValueError, OSError, subprocess.TimeoutExpired, KeyError) as error:
        sys.exit(f"letscode team: {error}")


if __name__ == "__main__":
    main()
