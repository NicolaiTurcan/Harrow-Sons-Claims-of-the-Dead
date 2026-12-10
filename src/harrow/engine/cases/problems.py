"""Mistakes found in a case folder, each with the file and the place in it."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Problem:
    file: str
    """Path inside the case folder, with forward slashes on every OS."""
    where: str
    """Place in the file, such as `facts[2].unlock`; empty for the file as a whole."""
    message: str

    def __str__(self) -> str:
        place = f"{self.file}: {self.where}" if self.where else self.file
        return f"{place}: {self.message}"


class CaseError(Exception):
    """The case folder has mistakes; `problems` lists all of them."""

    def __init__(self, folder: Path, problems: Sequence[Problem]) -> None:
        self.problems = list(problems)
        lines = "\n".join(f"  {problem}" for problem in self.problems)
        count = "1 problem" if len(self.problems) == 1 else f"{len(self.problems)} problems"
        super().__init__(f"{folder} has {count}:\n{lines}")
