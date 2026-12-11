from pathlib import Path

import pytest
import yaml

from harrow.engine.cases.loader import load_case
from harrow.engine.playthroughs import Playthrough, replay

CASES = Path(__file__).parents[1] / "cases"
GOLDEN_PATHS = sorted(CASES.glob("*/playthroughs/*.yaml"))


@pytest.mark.parametrize("path", GOLDEN_PATHS, ids=lambda path: f"{path.parts[-3]}/{path.stem}")
def test_golden_path_reaches_its_ending(path: Path) -> None:
    case = load_case(path.parents[1])
    playthrough = Playthrough.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))

    state = replay(case, playthrough)

    assert case.is_over(state)
    assert case.ending(state).id == playthrough.ending == path.stem


def test_every_ending_of_the_tutorial_has_a_golden_path() -> None:
    case = load_case(CASES / "00_missing_ledger")
    folder = case.folder / "playthroughs"

    assert {path.stem for path in folder.glob("*.yaml")} == {ending.id for ending in case.endings}
