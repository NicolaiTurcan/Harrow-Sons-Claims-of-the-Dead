"""Random playthroughs, to find what golden paths cannot: crashes, games that never end and
content that no player reaches.

Run number `seed` plays the case with that game seed and picks each action with `Random(seed)`,
so the same number of runs always gives the same report. The random player is not uniform: an
action it has not done yet in this run is likelier than one it has, and the accusation is rare,
so a run looks around before it ends. Lines get a random tactic, and an accusation names
`suicide` or an NPC with random evidence from the notebook.
"""

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from random import Random

from harrow.engine.actions import (
    Accusation,
    Accuse,
    Action,
    Line,
    PutBack,
    RefusedError,
    Tactic,
    Talk,
    act,
)
from harrow.engine.cases.schema import Case
from harrow.engine.choices import candidates
from harrow.engine.playthroughs import action_yaml
from harrow.engine.state import CaseState

MAX_ACTIONS = 3000
"""A run this long is reported as one that never ends: the clock runs out long before."""

TACTICS: dict[Tactic, float] = {"ask": 0.5, "persuade": 0.25, "press": 0.2, "rude": 0.05}
"""How often the random player uses each tactic."""

REPEATED = 0.3
"""Weight of an action the run has done before, against 1 for a new one."""

ACCUSATION = 0.005
"""Weight of each accusation: rare, so a run takes a few hundred actions before it ends."""

PUT_BACK = 0.1
"""Weight of putting evidence back: allowed, but it undoes progress."""


@dataclass
class Reached:
    """Everything that at least one run reached."""

    evidence: set[str] = field(default_factory=set[str])
    facts: set[str] = field(default_factory=set[str])
    hotspots: set[str] = field(default_factory=set[str])
    scenes: set[str] = field(default_factory=set[str])
    deals: set[str] = field(default_factory=set[str])

    def add(self, state: CaseState) -> None:
        self.evidence |= state.collected
        self.facts |= state.revealed
        self.hotspots |= state.examined
        self.scenes |= state.visited
        self.deals |= state.answered


@dataclass
class FuzzReport:
    runs: int
    lengths: list[int] = field(default_factory=list[int])
    """The number of actions of each run."""
    endings: Counter[str] = field(default_factory=Counter[str])
    failures: list[str] = field(default_factory=list[str])
    """A crash, a run stuck with nothing to do, or a run that never ends: each is a bug."""
    reached: Reached = field(default_factory=Reached)


def fuzz(case: Case, runs: int) -> FuzzReport:
    """Play `runs` random games, with seeds 0 to `runs - 1`."""
    report = FuzzReport(runs)
    for seed in range(runs):
        state, length, failure = play(case, seed)
        report.lengths.append(length)
        report.reached.add(state)
        if failure is not None:
            report.failures.append(f"seed {seed}: {failure}")
        else:
            report.endings[case.ending(state).id] += 1
    return report


def play(case: Case, seed: int) -> tuple[CaseState, int, str | None]:
    """The last state of one random game, its number of actions and what went wrong, if
    anything."""
    rng = Random(seed)
    state = case.first_state(seed)
    done: set[str] = set()
    for count in range(MAX_ACTIONS):
        if case.is_over(state):
            return state, count, failed_ending(case, state)
        for action in shuffled(case, state, done, rng):
            try:
                after = act(case, state, action)
            except RefusedError:
                continue
            except Exception as exc:  # anything else is a bug, and finding it is the point
                return state, count, f"action {count + 1}, {action_yaml(action)}: {error(exc)}"
            done.add(action_yaml(action))
            state = after
            break
        else:
            return state, count, f"stuck after {count} actions: nothing is possible"
    return state, MAX_ACTIONS, f"not over after {MAX_ACTIONS} actions"


def failed_ending(case: Case, state: CaseState) -> str | None:
    """What is wrong with a finished game: no ending, or a state a save cannot restore."""
    try:
        case.ending(state)
    except Exception as exc:  # the loader should make sure the last ending always applies
        return f"no ending: {error(exc)}"
    if CaseState.model_validate_json(state.model_dump_json()) != state:
        return "the last state changes when it is saved and loaded"
    return None


def error(exc: Exception) -> str:
    return f"{type(exc).__name__}: {exc}"


def shuffled(case: Case, state: CaseState, done: set[str], rng: Random) -> list[Action]:
    """The candidate actions in a random order in which heavier ones tend to come first, so the
    first possible one is picked with odds that follow the weights."""
    keyed: list[tuple[float, Action]] = []
    for action, weight in weighted(case, state, rng):
        odds = weight * REPEATED if action_yaml(action) in done else weight
        keyed.append((rng.random() ** (1 / odds), action))
    keyed.sort(key=lambda pair: pair[0], reverse=True)
    return [action for _, action in keyed]


def weighted(case: Case, state: CaseState, rng: Random) -> Iterator[tuple[Action, float]]:
    for action in candidates(case, state):
        match action:
            case Talk(talk=line):
                tactic = rng.choices(list(TACTICS), weights=list(TACTICS.values()))[0]
                yield Talk(talk=Line(npc=line.npc, topic=line.topic, tactic=tactic)), 1.0
            case PutBack():
                yield action, PUT_BACK
            case Accuse():
                yield action, ACCUSATION
            case _:
                yield action, 1.0
    notebook = sorted(state.notebook)
    if notebook:
        for npc_id in case.npcs:
            motive, means, opportunity = (rng.choice(notebook) for _ in range(3))
            accusation = Accusation(
                suspect=npc_id, motive=motive, means=means, opportunity=opportunity
            )
            yield Accuse(accuse=accusation), ACCUSATION


def unreached(case: Case, reached: Reached) -> dict[str, list[str]]:
    """What no run reached, by kind, in the order of the case files."""
    return {
        "evidence": [e for e in case.evidence if e not in reached.evidence],
        "scenes": [s for s in case.scenes if s not in reached.scenes],
        "hotspots": [
            f"{scene_id}.{hotspot.id}"
            for scene_id, scene in case.scenes.items()
            for hotspot in scene.hotspots
            if hotspot.id not in reached.hotspots
        ],
        "facts": [
            f"{npc_id}.{fact.id}"
            for npc_id, npc in case.npcs.items()
            for fact in npc.facts
            if fact.id not in reached.facts
        ],
        "deals": [
            f"{npc_id}.{deal.id}"
            for npc_id, npc in case.npcs.items()
            for deal in npc.deals
            if deal.id not in reached.deals
        ],
    }
