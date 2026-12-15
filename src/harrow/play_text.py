"""Developer console `hs play-text`: play a case through the engine's actions.

Never shown to players, so its own words are English only; the case texts come in the chosen
language. Each turn shows the clock, the scene, trust, pressure, flags and the notebook, then a
numbered list of what can be done now. Commands:

    7               do action 7
    7 press         action 7, a line of dialogue, with another tactic: persuade, press or rude
    move: pantry    any action written as in a golden path, even one the list leaves out, such as
                    accuse: {suspect: widow, motive: will, means: receipt, opportunity: hobbs}
    save <file>     write the seed and the actions so far: the start of a golden path
    quit            stop; so does the end of the input

A topic marked `*` has a fact that the NPC would tell now.

With `--llm` the NPCs speak through the model: after a line of dialogue or a piece of evidence
shown, the console asks for Graves's own words and prints the NPC's checked reply, then what the
lore search did for the line. Without it the console needs no model at all.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, TextIO, get_args

import yaml
from pydantic import TypeAdapter, ValidationError

from harrow.agents.npc_prompt import HERO, Exchange, NpcTurn, npc_name
from harrow.engine.actions import (
    Action,
    Examine,
    Move,
    Present,
    RefusedError,
    Tactic,
    Take,
    Talk,
    act,
)
from harrow.engine.cases.schema import CANONICAL_LANGUAGE, Case
from harrow.engine.choices import choices
from harrow.engine.conditions import holds
from harrow.engine.playthroughs import Playthrough, action_yaml, playthrough_yaml
from harrow.engine.state import CaseState, Presentation
from harrow.engine.values import Id, clock_from_minutes
from harrow.i18n import t, use_case

if TYPE_CHECKING:  # the voice loads Pydantic AI, which only `--llm` needs
    from harrow.agents.npc_voice import Spoken
    from harrow.knowledge.retrieval import Lore

ACTION = TypeAdapter[Action](Action)
TACTICS: tuple[Tactic, ...] = get_args(Tactic.__value__)
QUIT = {"quit", "q", "exit"}

type Speaker = Callable[[NpcTurn], Spoken]
"""Puts a turn into the NPC's words: the model, or a stub in tests."""


class InputError(Exception):
    """What the developer typed is not a command; the message says why."""


@dataclass
class Console:
    case: Case
    seed: int
    out: TextIO
    speak: Speaker | None = None
    language: str = CANONICAL_LANGUAGE
    state: CaseState = field(init=False)
    played: list[Action] = field(default_factory=list[Action])
    history: dict[Id, list[Exchange]] = field(default_factory=dict[Id, list[Exchange]])
    lines: TextIO | None = None

    def __post_init__(self) -> None:
        self.state = self.case.first_state(self.seed)

    def say(self, text: str = "") -> None:
        print(text, file=self.out)

    def run(self, lines: TextIO) -> CaseState:
        self.lines = lines
        use_case(self.case)
        self.say(f"{text('title')} (seed {self.seed})")
        self.say(text("intro"))
        menu = self.show()
        while True:
            command = self.ask("> ")
            if command is None or command in QUIT:
                return self.state
            if self.obey(command, menu):
                menu = self.show()

    def ask(self, prompt: str) -> str | None:
        """The next line typed, stripped; None at the end of the input."""
        self.out.write(prompt)
        self.out.flush()
        line = self.lines.readline() if self.lines is not None else ""
        return line.strip() if line else None

    def obey(self, command: str, menu: list[Action]) -> bool:
        """Whether to show the state and the menu again: after an action, or on an empty line."""
        if not command:
            return True
        if command.startswith("save "):
            self.save(Path(command.removeprefix("save ").strip()))
            return False
        try:
            action = parse(command, menu)
            after = act(self.case, self.state, action)
        except (InputError, RefusedError) as exc:
            self.say(f"! {exc}")
            return False
        self.voice(after, action)
        for line in report(self.case, self.state, after, action):
            self.say(line)
        self.state = after
        self.played.append(action)
        return True

    def voice(self, after: CaseState, action: Action) -> None:
        """With the model: Graves's own words for a line or a showing, and the NPC's reply."""
        match action:
            case Talk(talk=line) if line.tactic != "rude":
                npc_id, shown, topic = line.npc, None, line.topic
            case Present(present=presentation):
                npc_id, shown, topic = presentation.npc, presentation.evidence, None
            case _:
                return
        if self.speak is None:
            return
        words = self.ask(f"{HERO} says> ")
        if not words:
            return
        history = self.history.setdefault(npc_id, [])
        turn = NpcTurn(
            case=self.case,
            npc_id=npc_id,
            before=self.state,
            after=after,
            words=words,
            language=self.language,
            shown=shown,
            history=tuple(history),
            topic=topic,
        )
        spoken = self.speak(turn)
        name = npc_name(self.case, npc_id)
        self.say(f'{name} ({spoken.emotion}): "{spoken.text}"')
        for note in spoken.notes:
            self.say(f"  {HERO} notes: {note}")
        if spoken.failure is not None:
            self.say(f"  [fixed line: {spoken.failure}]")
        if spoken.lore is not None:
            self.say(f"  [{lore_report(spoken.lore)}]")
        history += [Exchange(HERO, words), Exchange(name, spoken.text)]

    def save(self, path: Path) -> None:
        ending = self.case.ending(self.state).id if self.case.is_over(self.state) else None
        playthrough = Playthrough(seed=self.seed, ending=ending, actions=self.played)
        path.write_text(playthrough_yaml(playthrough), encoding="utf-8")
        self.say(f"saved {len(self.played)} actions to {path}")

    def show(self) -> list[Action]:
        """Print the state and the numbered menu; the menu."""
        menu = choices(self.case, self.state)
        self.say()
        for line in status(self.case, self.state):
            self.say(line)
        if self.case.is_over(self.state):
            self.say("The case is over: save <file> or quit.")
        for number, action in enumerate(menu, start=1):
            self.say(f"{number:>3}  {action_yaml(action)}{label(self.case, self.state, action)}")
        return menu


def lore_report(lore: Lore) -> str:
    """Such as `lore retrieve, best 0.62: agnes.md: Her work 0.62; wrenfield_house.md: ...`."""
    if lore.route == "direct":
        return "lore direct: small talk, no search"
    best = "none" if lore.best is None else f"{lore.best:.2f}"
    found = "; ".join(f"{hit.chunk.file}: {hit.chunk.section} {hit.score:.2f}" for hit in lore.hits)
    queries = " -> ".join(repr(query) for query in lore.queries)
    return f"lore {lore.route} {queries}, best {best}: {found or 'nothing good enough'}"


def text(key: str, /, **params: object) -> str:
    return t(f"case.{key}", **params)


def parse(command: str, menu: list[Action]) -> Action:
    """A number from the menu, with a tactic for a line of dialogue, or an action in YAML."""
    number, _, tactic = command.partition(" ")
    if not number.isdigit():
        return action_from_yaml(command)
    if not menu:
        raise InputError("nothing can be done now")
    if not 1 <= int(number) <= len(menu):
        raise InputError(f"choose a number from 1 to {len(menu)}")
    action = menu[int(number) - 1]
    if not tactic:
        return action
    if not isinstance(action, Talk):
        raise InputError("only a line of dialogue takes a tactic")
    if tactic not in TACTICS:
        raise InputError(f"a tactic is one of: {', '.join(TACTICS)}")
    return Talk(talk=action.talk.model_copy(update={"tactic": tactic}))


def action_from_yaml(command: str) -> Action:
    try:
        return ACTION.validate_python(yaml.safe_load(command))
    except yaml.YAMLError as exc:
        raise InputError(f"not YAML: {exc}") from exc
    except ValidationError as exc:
        error = exc.errors()[0]
        place = ".".join(str(part) for part in error["loc"][1:])  # [0] is the kind of action
        message = error["msg"].removeprefix("Value error, ")
        raise InputError(f"{place}: {message}" if place else message) from exc


def label(case: Case, state: CaseState, action: Action) -> str:
    """What the player would see for a menu line, and `*` for a topic with news."""
    match action:
        case Move(move=scene_id):
            return f"  - {text(f'scenes.{scene_id}.title')}"
        case Examine(examine=hotspot_id):
            return f"  - {text(f'scenes.{state.scene}.hotspots.{hotspot_id}.name')}"
        case Take(take=evidence_id) | Present(present=Presentation(evidence=evidence_id)):
            return f"  - {text(f'evidence.{evidence_id}.name')}"
        case Talk(talk=line) if line.topic and has_news(case, state, line.npc, line.topic):
            return "  *"
        case _:
            return ""


def has_news(case: Case, state: CaseState, npc_id: str, topic: str) -> bool:
    return any(
        fact.topic == topic and fact.id not in state.revealed and holds(fact.unlock, state)
        for fact in case.npcs[npc_id].facts
    )


def status(case: Case, state: CaseState) -> list[str]:
    talking = f" | talking to {state.talking_to}" if state.talking_to else ""
    lines = [f"== {clock_from_minutes(state.clock)} | {state.scene}{talking} =="]
    lines.append("trust:    " + ", ".join(f"{npc} {value}" for npc, value in state.trust.items()))
    lines.append("pressure: " + ", ".join(f"{npc} {v}" for npc, v in state.pressure.items()))
    lines.append("flags:    " + ", ".join(sorted(state.flags)))
    lines.append("notebook: " + ", ".join(sorted(state.notebook)))
    lines += [
        f"{npc} refuses to talk until {clock_from_minutes(until)}"
        for npc, until in state.refusing.items()
        if until > state.clock
    ]
    lines += [
        f"{scene} is closed until {clock_from_minutes(until)}"
        for scene, until in state.closed.items()
        if until > state.clock
    ]
    if not case.is_over(state):
        return lines
    ending = case.ending(state)
    lines.append(f"ENDING {ending.id}: {text(f'endings.{ending.id}.title')}")
    lines.append(text(f"endings.{ending.id}.text"))
    return lines


def report(case: Case, before: CaseState, after: CaseState, action: Action) -> list[str]:
    """What happened: the texts Graves sees and hears, then every change to the state."""
    minutes = after.clock - before.clock
    lines = [f"({minutes} minutes)"] if minutes else []
    match action:
        case Examine(examine=hotspot_id) if after.scene == before.scene:
            key = f"scenes.{before.scene}.hotspots.{hotspot_id}"
            lines += [
                text(f"{key}.name"),
                text(f"{key}.description"),
                f"  {text(f'{key}.thought')}",
            ]
        case Examine():
            lines.append(f"Caught searching {before.scene}: put out into {after.scene}.")
        case Talk(talk=line) if line.tactic == "rude":
            lines.append(f'{line.npc}: "{text(f"npcs.{line.npc}.rebuff")}"')
        case _:
            pass
    lines += told(case, before, after)
    lines += changes(before, after)
    lines += offers(case, before, after)
    return lines


def told(case: Case, before: CaseState, after: CaseState) -> list[str]:
    """The facts told by this action, in the order of the NPC files."""
    return [
        f"{npc_id} tells {fact.id}: {fact.knowledge}\n"
        f"  notebook: {text(f'npcs.{npc_id}.facts.{fact.id}.notebook')}"
        for npc_id, npc in case.npcs.items()
        for fact in npc.facts
        if fact.id in after.revealed - before.revealed
    ]


def changes(before: CaseState, after: CaseState) -> list[str]:
    lines: list[str] = []
    for name, old, new in (
        ("trust", before.trust, after.trust),
        ("pressure", before.pressure, after.pressure),
    ):
        lines += [f"{name} {npc} {old[npc]} -> {new[npc]}" for npc in new if new[npc] != old[npc]]
    lines += [f"flag + {flag}" for flag in sorted(after.flags - before.flags)]
    lines += [f"notebook + {item}" for item in sorted(after.notebook - before.notebook)]
    lines += [f"notebook - {item}" for item in sorted(before.notebook - after.notebook)]
    return lines


def offers(case: Case, before: CaseState, after: CaseState) -> list[str]:
    """Deals that this action has just put on offer."""
    return [
        f"{npc_id} offers {deal.id}: {text(f'npcs.{npc_id}.deals.{deal.id}.offer')}"
        for npc_id, npc in case.npcs.items()
        for deal in npc.deals
        if deal.id not in after.answered
        and holds(deal.offered_when, after)
        and not holds(deal.offered_when, before)
    ]


def play_text(
    case: Case,
    seed: int,
    lines: TextIO,
    out: TextIO,
    speak: Speaker | None = None,
    language: str = CANONICAL_LANGUAGE,
) -> CaseState:
    """Play `case` from `lines` until quit or the end of the input; the last state."""
    return Console(case, seed, out, speak=speak, language=language).run(lines)
