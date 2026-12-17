import shutil
from pathlib import Path

import pytest

from harrow.cli import main
from harrow.engine.cases.loader import load_case
from harrow.engine.playthroughs import check_playthroughs

ROOT = Path(__file__).parents[1]
MANOR = Path(__file__).parent / "cases" / "manor"
CASES = [ROOT / "cases" / "00_missing_ledger", ROOT / "cases" / "01_greyhallow", MANOR]


@pytest.mark.parametrize("folder", CASES, ids=lambda folder: folder.name)
def test_every_ending_is_reached_by_its_golden_path(folder: Path) -> None:
    assert check_playthroughs(load_case(folder)) == []


def manor_with(tmp_path: Path, file: str, text: str) -> list[str]:
    """The golden path problems of the manor after writing `text` into `playthroughs/<file>`."""
    folder = Path(shutil.copytree(MANOR, tmp_path / "manor"))
    (folder / "playthroughs" / file).write_text(text, encoding="utf-8")
    return [str(problem) for problem in check_playthroughs(load_case(folder))]


@pytest.mark.parametrize(
    ("file", "text", "problem"),
    [
        (
            "wrong_verdict.yaml",
            "ending: justice\nactions:\n  - accuse: {suspect: suicide}\n",
            "playthroughs/wrong_verdict.yaml: ending: the actions reach 'wrong_verdict' instead",
        ),
        (
            "wrong_verdict.yaml",
            "ending: wrong_verdict\nactions:\n  - move: pantry\n  - move: cellar\n",
            "playthroughs/wrong_verdict.yaml: actions[1]: refused: scene 'cellar' is not open",
        ),
        (
            "wrong_verdict.yaml",
            "ending: wrong_verdict\nactions:\n  - move: pantry\n",
            "playthroughs/wrong_verdict.yaml: actions: the case is not over after the last action",
        ),
        (
            "wrong_verdict.yaml",
            "ending: wrong_verdict\nactions:\n  - fly: pantry\n",
            "playthroughs/wrong_verdict.yaml: actions[0]: an action is a mapping with one key",
        ),
    ],
)
def test_a_broken_golden_path_is_reported(
    tmp_path: Path, file: str, text: str, problem: str
) -> None:
    problems = manor_with(tmp_path, file, text)

    assert any(found.startswith(problem) for found in problems), problems
    assert "playthroughs/wrong_verdict.yaml: missing: every ending needs a golden path" in problems


def test_validate_case_fails_on_a_broken_golden_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = Path(shutil.copytree(MANOR, tmp_path / "manor"))
    (folder / "playthroughs" / "unsolved.yaml").unlink()

    assert main(["validate-case", str(folder)]) == 1
    assert "playthroughs/unsolved.yaml: missing: every ending" in capsys.readouterr().err


TELL_THE_LIE = "  - talk: {npc: widow, topic: the_night}\n"
UNCAUGHT = "no golden path tells this lie and then breaks it"
TOLD_NEVER_BROKEN = f"""ending: wrong_verdict
actions:
  - move: pantry
{TELL_THE_LIE}  - accuse: {{suspect: suicide}}
"""


@pytest.mark.parametrize("told", [False, True], ids=["never told", "told, never broken"])
def test_a_lie_no_golden_path_tells_and_breaks_is_reported(tmp_path: Path, told: bool) -> None:
    folder = Path(shutil.copytree(MANOR, tmp_path / "manor"))
    justice = folder / "playthroughs" / "justice.yaml"
    justice.write_text(justice.read_text(encoding="utf-8").replace(TELL_THE_LIE, ""), "utf-8")
    if told:
        (folder / "playthroughs" / "wrong_verdict.yaml").write_text(TOLD_NEVER_BROKEN, "utf-8")

    problems = [str(problem) for problem in check_playthroughs(load_case(folder))]

    assert problems == [f"npcs/widow.yaml: facts[0]: {UNCAUGHT}"]
