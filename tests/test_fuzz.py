import re
import shutil
from pathlib import Path

import pytest

from harrow.cli import main
from harrow.engine import fuzz as fuzz_module
from harrow.engine.actions import Action, Take, act
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.engine.fuzz import fuzz, unreached
from harrow.engine.state import CaseState

MANOR = Path(__file__).parent / "cases" / "manor"


def test_random_games_of_the_test_case_end_and_reach_everything() -> None:
    case = load_case(MANOR)
    report = fuzz(case, 30)

    assert report.failures == []
    assert sum(report.endings.values()) == 30
    assert all(ids == [] for ids in unreached(case, report.reached).values())


def test_the_same_number_of_games_gives_the_same_report() -> None:
    case = load_case(MANOR)

    assert fuzz(case, 10) == fuzz(case, 10)


def test_evidence_nobody_can_collect_is_reported(tmp_path: Path) -> None:
    folder = Path(shutil.copytree(MANOR, tmp_path / "manor"))
    library = folder / "scenes" / "library.yaml"
    text = library.read_text(encoding="utf-8")
    # The drawer opens only once the widow is accused, and the accusation ends the case.
    library.write_text(
        text.replace("available_when: {flag: found_key}", "available_when: {accused: widow}"),
        encoding="utf-8",
    )
    case = load_case(folder)

    missed = unreached(case, fuzz(case, 30).reached)

    assert missed["evidence"] == ["receipt"]
    assert missed["hotspots"] == ["library.drawer"]


def test_a_crash_names_the_seed_and_the_action(monkeypatch: pytest.MonkeyPatch) -> None:
    def act_failing_on_take(case: Case, state: CaseState, action: Action) -> CaseState:
        after = act(case, state, action)
        if isinstance(action, Take):
            raise ZeroDivisionError("division by zero")
        return after

    monkeypatch.setattr(fuzz_module, "act", act_failing_on_take)

    failures = fuzz(load_case(MANOR), 3).failures

    assert len(failures) == 3
    found = r"seed 0: action \d+, take: [a-z_]+: ZeroDivisionError: division by zero"
    assert re.fullmatch(found, failures[0]), failures[0]


def test_validate_case_reports_the_random_games(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["validate-case", str(MANOR), "--fuzz", "20"]) == 0
    out = capsys.readouterr().out
    assert "fuzz: 20 random games (seeds 0 to 19)" in out
    assert "  endings: justice " in out


def test_validate_case_fails_when_the_random_games_crash(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def crash(case: Case, state: CaseState, action: Action) -> CaseState:
        raise RuntimeError("broken engine")

    monkeypatch.setattr(fuzz_module, "act", crash)

    assert main(["validate-case", str(MANOR), "--fuzz", "1"]) == 1
    assert "seed 0: action 1, " in capsys.readouterr().err
