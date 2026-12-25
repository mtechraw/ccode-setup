"""Resolve a Claude marketplace by its registered ID, including renamed checkouts."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
NAME = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())["name"]
REPO = "mtechraw/letscode-cli"


def claude(*args, capture=False, check=True):
    return subprocess.run(["claude", "plugin", *args], check=check, text=True,
                          stdout=subprocess.PIPE if capture else None)


def entries():
    return json.loads(claude("marketplace", "list", "--json", capture=True).stdout)


def local(entry):
    return entry.get("source") == "directory" and Path(entry["path"]).resolve() == ROOT


def previous(entry):
    return entry["name"] != NAME and (local(entry) or entry.get("repo") == REPO)


def official(entry):
    return entry.get("source") == "github" and entry.get("repo") == REPO


def register(force_local):
    markets = entries()
    current = next((m for m in markets if m["name"] == NAME), None)
    if current and local(current):
        print(f"Using {NAME} from {ROOT}")
        return
    if current and not official(current):
        sys.exit(f"Unexpected source for {NAME}. Check claude plugin marketplace list before installing.")
    renamed = any(local(m) and previous(m) for m in markets)
    if not force_local and not any(previous(m) for m in markets):
        if current:
            if claude("marketplace", "update", NAME, check=False).returncode:
                sys.exit(f"Could not refresh {NAME}. Retry with ./install.sh --local")
            return
        added = claude("marketplace", "add", REPO, "--sparse", ".claude-plugin", "plugins", check=False)
        if not added.returncode and any(m["name"] == NAME and official(m) for m in entries()):
            return
        print(f"GitHub did not register {NAME}. Using this checkout.", file=sys.stderr)

    source = ROOT
    if renamed:
        # Claude caches the original name by source path. A stable alias lets the
        # replacement install before we disable anything from the old source.
        source = Path.home() / ".local/share/letscode/marketplace"
        source.parent.mkdir(parents=True, exist_ok=True)
        if not source.is_symlink() and not source.exists():
            source.symlink_to(ROOT, target_is_directory=True)
        if source.resolve() != ROOT:
            sys.exit(f"{source} points to a different checkout. Check its target before retrying.")
    claude("marketplace", "add", str(source))
    if not any(m["name"] == NAME and local(m) for m in entries()):
        sys.exit(f"Claude did not register {NAME} from {source}. Check claude plugin marketplace list.")


def retire_duplicates():
    old = {m["name"] for m in entries() if previous(m)}
    if not old:
        return
    plugins = json.loads(claude("list", "--json", capture=True).stdout)
    enabled = {p["id"] for p in plugins if p.get("enabled") and p.get("scope") == "user"}
    for plugin in sorted(enabled):
        key, _, market = plugin.partition("@")
        if market not in old:
            continue
        replacement = "letscode-cli-hud" if key.endswith("-hud") else key
        if replacement in ("engineering-mentor", "letscode-cli-hud") and f"{replacement}@{NAME}" in enabled:
            claude("disable", plugin, "--scope", "user")


if __name__ == "__main__":
    if sys.argv[1] == "retire":
        retire_duplicates()
    else:
        register(sys.argv[1] == "local")
