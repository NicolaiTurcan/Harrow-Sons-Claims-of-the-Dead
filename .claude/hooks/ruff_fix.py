"""PostToolUse hook for Claude Code: format and lint-fix a Python file right after it is edited.

Problems ruff cannot fix are sent back to Claude so they get fixed in the same turn.
"""

import json
import os
import subprocess
import sys
from pathlib import Path


def run_ruff(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    command = ["uv", "run", "--quiet", "ruff", *args]
    return subprocess.run(command, cwd=project, capture_output=True, text=True, check=False)  # noqa: S603


def main() -> None:
    event = json.load(sys.stdin)
    tool_input = event.get("tool_input") or {}
    path = Path(tool_input.get("file_path", ""))
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path.cwd())).resolve()

    if path.suffix not in {".py", ".pyi"} or not path.resolve().is_relative_to(project):
        return

    run_ruff(project, "format", "--force-exclude", str(path))
    result = run_ruff(project, "check", "--fix", "--force-exclude", str(path))
    if result.returncode != 0:
        details = (result.stdout + result.stderr).strip()
        reason = f"ruff left problems in {path} that need a manual fix:\n{details}"
        print(json.dumps({"decision": "block", "reason": reason}))


if __name__ == "__main__":
    main()
