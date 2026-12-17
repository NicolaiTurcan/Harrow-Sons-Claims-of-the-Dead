"""Developer console `hs play-text`: play a case through the turn graph.

Never shown to players, so its own words are English only; the case texts come in the chosen
language. Each turn shows the clock, the scene, trust, pressure, flags and the notebook, then a
numbered list of what can be done now. Commands:

    7               do action 7
    7 press         action 7, a line of dialogue, with another tactic: persuade, press or rude
    move: pantry    any action written as in a golden path, even one the list leaves out, such as
                    accuse: {suspect: widow, motive: will, means: receipt, opportunity: hobbs}
    save <file>     write the seed and the actions so far: the start of a golden path
    slots           list the save slots of the case
    slot save 2     save the game to slot 2 (of 3); the game is also saved after every turn
    slot load 2     go on from slot 2
    quit            stop; so does the end of the input

A topic marked `*` has a fact that the NPC would tell now. A deal on offer waits for `accept` or
`decline`, and an accusation for `confirm` or `back`, before anything else.

With `--llm` the NPCs speak through the model: after a line of dialogue or a piece of evidence
shown, the console asks for Graves's own words and prints the NPC's checked reply, then what the
lore search did for the line. In a conversation anything typed that is not a number, a command or
an action is Graves's free line: the intent classifier and the model decide its tactic and topic,
and the console prints what they decided. Without `--llm` the console needs no model at all.
`--continue` goes on with the game played last.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO, cast, get_args

import yaml
from pydantic import TypeAdapter, ValidationError

from harrow.agents.graph import Choice
from harrow.agents.npc_prompt import HERO, npc_name
from harrow.agents.turn import LoreReport, Question, Reply, Understood
from harrow.engine.actions import (
    ACTION_KINDS,
    Accuse,
    Action,
    Examine,
    Move,
    Present,
    RefusedError,
    Tactic,
    Take,
    Talk,
)
from harrow.engine.cases.schema import Case
from harrow.engine.choices import choices, is_possible
from harrow.engine.conditions import SUICIDE, holds
from harrow.engine.notebook import broken_now
from harrow.engine.playthroughs import Playthrough, action_yaml, playthrough_yaml
from harrow.engine.state import CaseState, Presentation
from harrow.engine.values import clock_from_minutes
from harrow.game import ANSWERS, Game, Games, Outcome, SaveError
from harrow.i18n import t, use_case

ACTION = TypeAdapter[Action](Action)
TACTICS: tuple[Tactic, ...] = get_args(Tactic.__value__)
QUIT = {"quit", "q", "exit"}
KINDS = frozenset(ACTION_KINDS.split(", "))


class InputError(Exception):
    """What the developer typed is not a command; the message says why."""


@dataclass
class Console:
    games: Games
    game: Game
    out: TextIO
    played: list[Action] | None = field(default_factory=list[Action])
    """The actions since the start, for `save <file>`; None in a game loaded or continued."""
    lines: TextIO | None = None

    @property
    def case(self) -> Case:
        return self.games.case

    def say(self, text: str = "") -> None:
        print(text, file=self.out)

    async def run(self, lines: TextIO) -> CaseState:
        self.lines = lines
        use_case(self.case)
        state = await self.game.state()
        self.say(f"{text('title')} (seed {state.seed})")
        self.say(text("intro"))
        menu = await self.show()
        while True:
            waiting = await self.game.question()
            command = self.ask(f"{' or '.join(ANSWERS[waiting['kind']])}> " if waiting else "> ")
            if command is None or command in QUIT:
                return await self.game.state()
            if await self.obey(command, menu, waiting):
                menu = await self.show()

    def ask(self, prompt: str) -> str | None:
        """The next line typed, stripped; None at the end of the input."""
        self.out.write(prompt)
        self.out.flush()
        line = self.lines.readline() if self.lines is not None else ""
        return line.strip() if line else None

    async def obey(self, command: str, menu: list[Action], waiting: Question | None) -> bool:
        """Whether to show the state and the menu again: after a turn, or on an empty line."""
        if not command:
            return True
        try:
            if command == "slots" or command.startswith(("slot ", "save ")):
                return await self.keep(command)
            if waiting is not None:
                return await self.answer(command)
            if self.is_free_line(command):
                return await self.say_line(command)
            return await self.play(parse(command, menu))
        except (InputError, RefusedError, SaveError) as exc:
            self.say(f"! {exc}")
            return False

    async def play(self, action: Action) -> bool:
        words = ""
        state = await self.game.state()
        if self.speaks(action) and is_possible(self.case, state, action):
            words = self.ask(f"{HERO} says> ") or ""
        outcome = await self.game.play(action, words)
        if outcome.refused is not None:
            raise RefusedError(outcome.refused)
        if not isinstance(action, Accuse):
            self.record(action)
        self.tell(outcome)
        return True

    def is_free_line(self, command: str) -> bool:
        """Words for the NPC Graves talks to, when the models can read them: not a number from
        the menu and not an action such as `move: pantry`. With nobody to talk to, the turn
        graph refuses them and says so."""
        if self.games.context.understand is None:
            return False
        first = command.split(maxsplit=1)[0]
        return not first.isdigit() and command.partition(":")[0].strip() not in KINDS

    async def say_line(self, words: str) -> bool:
        outcome = await self.game.say(words)
        if outcome.understood is not None:
            self.say(understood_line(outcome.understood))
        if outcome.refused is not None:
            raise RefusedError(outcome.refused)
        if outcome.action is not None:
            self.record(outcome.action)
        self.tell(outcome)
        if outcome.understood is not None and outcome.understood["suspect"] is not None:
            self.say(accusation_hint(self.case, outcome.understood["suspect"]))
        return True

    def speaks(self, action: Action) -> bool:
        if self.games.context.speak is None:
            return False
        match action:
            case Talk(talk=line):
                return line.tactic != "rude"
            case Present():
                return True
            case _:
                return False

    async def answer(self, command: str) -> bool:
        outcome = await self.game.answer(cast(Choice, command))
        if command == "back":
            self.say("The accusation is held back; nothing has changed.")
            return True
        if outcome.action is not None:
            self.record(outcome.action)
        self.tell(outcome)
        return True

    def record(self, action: Action) -> None:
        if self.played is not None:
            self.played.append(action)

    def tell(self, outcome: Outcome) -> None:
        if outcome.reply is not None:
            for line in reply_lines(self.case, outcome.reply):
                self.say(line)
        if outcome.action is not None:
            for line in report(self.case, outcome.before, outcome.after, outcome.action):
                self.say(line)

    async def keep(self, command: str) -> bool:
        """`save <file>`, `slots`, `slot save N` and `slot load N`."""
        match command.split():
            case ["save", *_]:
                await self.save(Path(command.removeprefix("save ").strip()))
                return False
            case ["slots"]:
                slots = await self.games.saves.slots(self.case.manifest.id)
                for slot in slots:
                    when = slot.saved_at.strftime("%Y-%m-%d %H:%M")
                    self.say(f"slot {slot.slot}: saved {when} UTC by version {slot.version}")
                if not slots:
                    self.say("no slots saved")
                return False
            case ["slot", "save", number] if number.isdigit():
                await self.games.save(self.game, int(number))
                self.say(f"saved to slot {number}")
                return False
            case ["slot", "load", number] if number.isdigit():
                self.game = await self.games.load(int(number))
                self.played = None
                self.say(f"loaded slot {number}")
                return True
            case _:
                raise InputError("slots, slot save <1-3> or slot load <1-3>")

    async def save(self, path: Path) -> None:
        if self.played is None:
            raise InputError("a golden path starts at the beginning: not after a load")
        state = await self.game.state()
        ending = self.case.ending(state).id if self.case.is_over(state) else None
        playthrough = Playthrough(seed=state.seed, ending=ending, actions=self.played)
        path.write_text(playthrough_yaml(playthrough), encoding="utf-8")
        self.say(f"saved {len(self.played)} actions to {path}")

    async def show(self) -> list[Action]:
        """Print the state and the numbered menu, or the question waiting; the menu."""
        state = await self.game.state()
        waiting = await self.game.question()
        self.say()
        for line in status(self.case, state):
            self.say(line)
        if waiting is not None:
            self.say(question_line(self.case, waiting))
            return []
        menu = choices(self.case, state)
        if self.case.is_over(state):
            self.say("The case is over: save <file> or quit.")
        for number, action in enumerate(menu, start=1):
            self.say(f"{number:>3}  {action_yaml(action)}{label(self.case, state, action)}")
        return menu


def reply_lines(case: Case, reply: Reply) -> list[str]:
    name = npc_name(case, reply["npc"])
    lines = [f'{name} ({reply["emotion"]}): "{reply["text"]}"']
    lines += [f"  {HERO} notes: {note}" for note in reply["notes"]]
    if reply["failure"] is not None:
        lines.append(f"  [fixed line: {reply['failure']}]")
    if reply["lore"] is not None:
        lines.append(f"  [{lore_report(reply['lore'])}]")
    return lines


def understood_line(understood: Understood) -> str:
    """Such as `[understood: press, topic the_night; llm, classifier 0.62, 840 ms]`."""
    topic = understood["topic"] or "none"
    milliseconds = understood["seconds"] * 1000
    how = (
        f"{understood['source']}, classifier {understood['confidence']:.2f}, {milliseconds:.0f} ms"
    )
    return f"[understood: {understood['intent']}, topic {topic}; {how}]"


def accusation_hint(case: Case, suspect: str) -> str:
    """What to type to make the accusation the line spoke of; it is never made for the player."""
    if suspect == SUICIDE:
        return "To close the case as a suicide: accuse: {suspect: suicide}"
    name = npc_name(case, suspect)
    return (
        f"To accuse {name}: accuse: {{suspect: {suspect}, motive: <evidence>, "
        "means: <evidence>, opportunity: <evidence>}"
    )


def question_line(case: Case, waiting: Question) -> str:
    if waiting["kind"] == "deal":
        offer = text(f"npcs.{waiting['npc']}.deals.{waiting['deal']}.offer")
        return f"{waiting['npc']} waits for an answer to {waiting['deal']}: {offer}"
    accusation = waiting["accusation"]
    named = ", ".join(f"{role} {value}" for role, value in accusation.items() if role != "suspect")
    suspect = npc_name(case, str(accusation["suspect"])) or str(accusation["suspect"])
    return f"Accuse {suspect}{': ' + named if named else ''}? This closes the case."


def lore_report(lore: LoreReport) -> str:
    """Such as `lore retrieve, best 0.62: agnes.md: Her work 0.62; wrenfield_house.md: ...`."""
    if lore["route"] == "direct":
        return "lore direct: small talk, no search"
    best = "none" if lore["best"] is None else f"{lore['best']:.2f}"
    used = "; ".join(f"{hit['file']}: {hit['section']} {hit['score']:.2f}" for hit in lore["used"])
    queries = " -> ".join(repr(query) for query in lore["queries"])
    return f"lore {lore['route']} {queries}, best {best}: {used or 'nothing good enough'}"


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
    lines.append("broken:   " + ", ".join(sorted(state.broken)))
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
    lines += [f"Graves: {text(f'{lie.key}.broken')}" for lie in broken_now(case, before, after)]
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
    lines += [f"broken + {fact}" for fact in sorted(after.broken - before.broken)]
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


async def play_text(
    games: Games, lines: TextIO, out: TextIO, seed: int, *, resume: bool = False
) -> CaseState:
    """Play from `lines` until quit or the end of the input; the last state. With `resume`, go
    on with the game played last, if there is one; `SaveError` if the case no longer fits it."""
    game = await games.last() if resume else None
    console = Console(games, game or await games.new(seed), out, played=None if game else [])
    if resume and game is None:
        console.say("No game to continue: a new one starts.")
    return await console.run(lines)
