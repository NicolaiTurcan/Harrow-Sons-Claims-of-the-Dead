"""PreToolUse guard for Claude Code.

- The user writes every commit by hand: block git commands that change history or the remote.
- uv.lock is generated: block hand edits, point to uv instead.
"""

import json
import re
import sys
from pathlib import PurePath

GIT_HISTORY_COMMAND = re.compile(
    r"\bgit\s+(?:-C\s+\S+\s+)?"
    r"(commit|push|tag|merge|rebase|reset|revert|cherry-pick|am|filter-branch)\b"
)
SHELL_TOOLS = {"Bash", "PowerShell"}
FILE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}


def deny(reason: str) -> None:
    decision = {"hookEventName": "PreToolUse", "permissionDecision": "deny"}
    decision["permissionDecisionReason"] = reason
    print(json.dumps({"hookSpecificOutput": decision}))


def main() -> None:
    event = json.load(sys.stdin)
    tool = event.get("tool_name", "")
    tool_input = event.get("tool_input") or {}

    if tool in SHELL_TOOLS:
        match = GIT_HISTORY_COMMAND.search(tool_input.get("command", ""))
        if match:
            deny(
                f"`git {match.group(1)}` is reserved for the user, who commits by hand. "
                "Leave the changes in the working tree and suggest a Conventional Commits message."
            )
    elif tool in FILE_TOOLS:
        path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        if PurePath(path).name == "uv.lock":
            deny("uv.lock is generated. Change dependencies with `uv add`, `uv remove`, `uv lock`.")


if __name__ == "__main__":
    main()
