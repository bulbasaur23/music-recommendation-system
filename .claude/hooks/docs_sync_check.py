"""Claude Code hook: keep the project's markdown docs in sync with code changes.

- Stop hook: if non-doc files changed (uncommitted) but no .md file changed,
  block the stop and tell Claude to update the docs.
- PreToolUse (Bash/PowerShell) hook: if a `git commit` is about to run with
  staged non-doc files but no staged .md file, deny it until the docs are
  updated and staged.

The Obsidian vault and CLAUDE.md are git-ignored (private, local only), so git
can't see them change. They count as updated when one of their .md files was
saved after the last commit.
"""

import json
import os
import subprocess
import sys

IGNORED_PREFIXES = (".claude/",)
LOCAL_DOCS = ("obsidian-vault", "CLAUDE.md")  # git-ignored docs, checked by file time

DOCS_HINT = (
    "Review and update EVERY affected markdown doc: "
    "obsidian-vault/STATUS.md (always: task progress, decisions log, how to run), "
    "CLAUDE.md (layout / rules), README.md, obsidian-vault/PROJECT_IDEA.md, "
    "obsidian-vault/ENGINEERING_GUIDE.md, obsidian-vault/MENTOR.md, "
    "obsidian-vault/concepts/*.md (new or changed concepts) and "
    "obsidian-vault/specs/* (if the design changed)."
)


def git_lines(root, *args):
    result = subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8"
    )
    if result.returncode != 0:
        return []
    return [p for p in result.stdout.split("\0") if p]


def split(paths):
    paths = [p.replace("\\", "/") for p in paths]
    paths = [p for p in paths if not p.startswith(IGNORED_PREFIXES)]
    docs = [p for p in paths if p.lower().endswith(".md")]
    code = [p for p in paths if not p.lower().endswith(".md")]
    return code, docs


def local_docs_updated(root):
    """True if a git-ignored doc (vault note, CLAUDE.md) was saved after the last commit."""
    result = subprocess.run(
        ["git", "log", "-1", "--format=%ct"], cwd=root, capture_output=True, text=True
    )
    try:
        last_commit = int(result.stdout.strip())
    except ValueError:
        return False
    for name in LOCAL_DOCS:
        path = os.path.join(root, name)
        if os.path.isfile(path):
            files = [path]
        else:
            files = [
                os.path.join(d, f)
                for d, _, names in os.walk(path)
                if ".obsidian" not in d
                for f in names
                if f.lower().endswith(".md")
            ]
        if any(os.path.getmtime(f) > last_commit for f in files):
            return True
    return False


def on_stop(root, data):
    if data.get("stop_hook_active"):
        return  # already reminded once this turn; avoid loops
    changed = git_lines(root, "diff", "--name-only", "-z", "HEAD")
    changed += git_lines(root, "ls-files", "--others", "--exclude-standard", "-z")
    code, docs = split(set(changed))
    if code and not docs and not local_docs_updated(root):
        print(json.dumps({
            "decision": "block",
            "reason": (
                "Docs sync check: these files changed but no markdown doc was "
                f"updated: {', '.join(sorted(code)[:15])}. {DOCS_HINT} "
                "If work is still in progress, record that in STATUS.md."
            ),
        }))


def on_pre_tool(root, data):
    command = (data.get("tool_input") or {}).get("command", "")
    if "git commit" not in command or "git add" in command:
        return  # only check plain commits; staged state is reliable then
    code, docs = split(git_lines(root, "diff", "--cached", "--name-only", "-z"))
    if code and not docs and not local_docs_updated(root):
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": (
                    "Docs sync check: the commit stages code "
                    f"({', '.join(sorted(code)[:15])}) but no markdown doc. "
                    f"{DOCS_HINT} Stage the doc updates, then commit again."
                ),
            }
        }))


def main():
    data = json.load(sys.stdin)
    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or "."
    event = data.get("hook_event_name")
    if event == "Stop":
        on_stop(root, data)
    elif event == "PreToolUse":
        on_pre_tool(root, data)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(0)  # never break the session because of this check
