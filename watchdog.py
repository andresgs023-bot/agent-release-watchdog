#!/usr/bin/env python3
"""Release watchdog for self-hosted agent frameworks (OpenClaw, Hermes Agent, any repo).

The problem it solves
---------------------
Agent frameworks ship fast. A release can change tool behaviour, rename a config key, or
tighten a permission - and a setup that worked yesterday quietly stops working. The failure
is silent: the daemon is up, the port is open, and the agent just does the wrong thing.

You find out from a customer on a Saturday, or you find out from this, on a Tuesday.

What it does
------------
- Polls the upstream release feed for each watched repo (no auth needed, public API).
- Compares against the last version it recorded on disk.
- On a change: writes a dated alert file and prints a diff of what moved.
- Exit code 10 when something changed, so cron/launchd/CI can act on it.

What it deliberately does NOT do
--------------------------------
- It does not auto-update. An unattended agent that upgrades itself unattended is a way to
  break production while nobody is watching. It tells you; you decide.
- It does not report "OK" into a channel nobody reads. Silence is the healthy state.

Usage
-----
    python3 watchdog.py --check                 # poll, record, alert on change
    python3 watchdog.py --status                # what is currently recorded
    python3 watchdog.py --reset-to <repo> <tag> # force an old state, to see it fire
"""
import argparse, json, sys, urllib.error, urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
STATE = HERE / "state.json"
ALERTS = HERE / "alerts"

WATCHED = [
    "openclaw/openclaw",
    "NousResearch/hermes-agent",
]

CHANGED = 10  # exit code a scheduler can branch on


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(d):
    STATE.write_text(json.dumps(d, indent=2) + "\n")


def latest_release(repo, timeout=25):
    """Newest release tag for a repo. Returns (tag, published_at, url) or an error string."""
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "agent-release-watchdog",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read())
    except urllib.error.HTTPError as e:
        # A repo with no releases 404s here. That is information, not a crash:
        # report it and keep watching the others.
        return None, f"HTTP {e.code}"
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"
    return {
        "tag": d.get("tag_name") or "",
        "name": (d.get("name") or "")[:80],
        "published_at": d.get("published_at") or "",
        "url": d.get("html_url") or "",
    }, None


def cmd_check(_a):
    ALERTS.mkdir(exist_ok=True)
    state = load()
    changed = []
    for repo in WATCHED:
        rel, err = latest_release(repo)
        if err:
            print(f"  {repo:<32} unreachable: {err}")
            continue
        prev = state.get(repo, {}).get("tag")
        cur = rel["tag"]
        if prev is None:
            print(f"  {repo:<32} first seen at {cur}")
        elif prev != cur:
            print(f"  {repo:<32} CHANGED  {prev}  ->  {cur}")
            changed.append((repo, prev, rel))
        else:
            print(f"  {repo:<32} unchanged {cur}")
        state[repo] = {**rel, "checked_at": now()}
    save(state)

    if not changed:
        print("\nnothing moved. no alert written - silence is the healthy state.")
        return 0

    stamp = now().replace(":", "").replace("-", "")[:15]
    path = ALERTS / f"alert-{stamp}.md"
    lines = [f"# Upstream release alert - {now()}", ""]
    for repo, prev, rel in changed:
        lines += [
            f"## {repo}",
            f"- was: `{prev}`",
            f"- now: `{rel['tag']}`  ({rel['name']})",
            f"- published: {rel['published_at']}",
            f"- notes: {rel['url']}",
            "",
            "Before upgrading a live host: read the notes for tool-behaviour and config-key",
            "changes, upgrade one node, verify it, then the rest. Never the whole fleet at once.",
            "",
        ]
    path.write_text("\n".join(lines))
    print(f"\nALERT written: {path}")
    return CHANGED


def cmd_status(_a):
    state = load()
    if not state:
        print("no state recorded yet - run --check first")
        return 0
    for repo, d in state.items():
        print(f"  {repo:<32} {d.get('tag','?'):<16} checked {d.get('checked_at','?')}")
    return 0


def cmd_reset(a):
    """Force an old version on purpose, so you can watch the alert fire.

    A watchdog that has only ever printed 'unchanged' is indistinguishable from one that
    is not looking. Break it deliberately before you trust its silence.
    """
    repo, tag = a.reset_to
    state = load()
    state.setdefault(repo, {})["tag"] = tag
    save(state)
    print(f"forced {repo} -> {tag}. run --check to watch the alert fire.")
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true")
    g.add_argument("--status", action="store_true")
    g.add_argument("--reset-to", nargs=2, metavar=("REPO", "TAG"))
    a = p.parse_args()
    if a.check:
        sys.exit(cmd_check(a))
    if a.status:
        sys.exit(cmd_status(a))
    sys.exit(cmd_reset(a))
