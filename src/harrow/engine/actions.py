"""What the player can do, and how each action changes a `CaseState`.

Golden paths, the fuzzer and the developer console all play through `act`. An action is a
one-key mapping, like an effect:

    - move: pantry
    - examine: key_hook
    - take: receipt
    - put_back: receipt
    - talk: {npc: widow, topic: the_night, tactic: press}
    - present: {evidence: receipt, npc: widow}
    - accept: quiet_settlement
    - accuse: {suspect: widow, motive: will, means: receipt, opportunity: butler_testimony}

Moving, examining and starting a conversation cost the minutes `case.yaml` gives them; the
lines of a conversation, presenting evidence in it, taking or putting back evidence and the
accusation are free. A line of dialogue or a presented piece of evidence reveals the facts on
its topic that are unlocked by then, so the engine, not the model, decides what an NPC tells.
After every action, a lie that has been told and is now broken by what Graves found is caught.
"""

from random import Random
from typing import Annotated, Literal, Self, assert_never

from pydantic import BaseModel, Discriminator, Tag, model_validator

from harrow.engine.cases.schema import Case, Deal, Hotspot, Npc, SearchRisk, Tactics
from harrow.engine.conditions import SUICIDE, holds
from harrow.engine.effects import apply, shifted
from harrow.engine.state import CaseState, Presentation, Role
from harrow.engine.values import STRICT, Id, clock_from_minutes, single_key

type Tactic = Literal["ask", "persuade", "press", "rude"]
"""`rude` is also what a line that tries to turn the model against its orders counts as."""


class RefusedError(Exception):
    """The action is not possible now. The message says why, for the developer console."""


class Move(BaseModel):
    model_config = STRICT
    move: Id


class Examine(BaseModel):
    model_config = STRICT
    examine: Id


class Take(BaseModel):
    """Keep the evidence of an examined object in the notebook."""

    model_config = STRICT
    take: Id


class PutBack(BaseModel):
    """Return evidence from the notebook to the object it came from."""

    model_config = STRICT
    put_back: Id


class Line(BaseModel):
    model_config = STRICT

    npc: Id
    topic: Id | None = None
    """None for small talk, which reveals nothing."""
    tactic: Tactic = "ask"


class Talk(BaseModel):
    """One line of dialogue: ask, persuade, press or be rude to an NPC, about a topic."""

    model_config = STRICT
    talk: Line


class Present(BaseModel):
    """Show evidence from the notebook to an NPC, which also asks about that evidence."""

    model_config = STRICT
    present: Presentation


class Accept(BaseModel):
    """Accept the deal an NPC offers now."""

    model_config = STRICT
    accept: Id


class Decline(BaseModel):
    model_config = STRICT
    decline: Id


class Accusation(BaseModel):
    """An NPC with evidence for motive, means and opportunity, or `suicide` with none."""

    model_config = STRICT

    suspect: Id
    motive: Id | None = None
    means: Id | None = None
    opportunity: Id | None = None

    @model_validator(mode="after")
    def slots_fit_the_verdict(self) -> Self:
        filled = self.slots()
        if self.suspect == SUICIDE and filled:
            raise ValueError("suicide takes no evidence")
        if self.suspect != SUICIDE and len(filled) < 3:
            raise ValueError("give evidence for motive, means and opportunity")
        return self

    def slots(self) -> dict[Role, Id]:
        slots: dict[Role, Id | None] = {
            "motive": self.motive,
            "means": self.means,
            "opportunity": self.opportunity,
        }
        return {role: evidence for role, evidence in slots.items() if evidence is not None}


class Accuse(BaseModel):
    """The final accusation. It ends the case; the confirmation is the interface's job."""

    model_config = STRICT
    accuse: Accusation


ACTION_KINDS = "move, examine, take, put_back, talk, present, accept, decline, accuse"

type Action = Annotated[
    Annotated[Move, Tag("move")]
    | Annotated[Examine, Tag("examine")]
    | Annotated[Take, Tag("take")]
    | Annotated[PutBack, Tag("put_back")]
    | Annotated[Talk, Tag("talk")]
    | Annotated[Present, Tag("present")]
    | Annotated[Accept, Tag("accept")]
    | Annotated[Decline, Tag("decline")]
    | Annotated[Accuse, Tag("accuse")],
    Discriminator(
        single_key,
        custom_error_type="action",
        custom_error_message=f"an action is a mapping with one key: {ACTION_KINDS}",
    ),
]


def act(case: Case, state: CaseState, action: Action) -> CaseState:
    """The state after the player does `action`; `RefusedError` if it cannot be done now."""
    if case.is_over(state):
        raise RefusedError("the case is over")
    return catch_lies(case, perform(case, state, action))


def catch_lies(case: Case, state: CaseState) -> CaseState:
    """Mark each lie that has been told and is now broken, whichever came first."""
    caught = {
        fact.id
        for npc in case.npcs.values()
        for fact in npc.facts
        if fact.broken_by is not None
        and fact.id in state.revealed
        and fact.id not in state.broken
        and holds(fact.broken_by, state)
    }
    if not caught:
        return state
    return state.model_copy(update={"broken": state.broken | caught})


def perform(case: Case, state: CaseState, action: Action) -> CaseState:
    match action:
        case Move(move=scene_id):
            return move(case, state, scene_id)
        case Examine(examine=hotspot_id):
            return examine(case, state, hotspot_id)
        case Take(take=evidence_id):
            return take(case, state, evidence_id)
        case PutBack(put_back=evidence_id):
            return put_back(case, state, evidence_id)
        case Talk(talk=line):
            return talk(case, state, line)
        case Present(present=shown):
            return present(case, state, shown)
        case Accept(accept=deal_id):
            return answer(case, state, deal_id, accepted=True)
        case Decline(decline=deal_id):
            return answer(case, state, deal_id, accepted=False)
        case Accuse(accuse=accusation):
            return accuse(case, state, accusation)
        case _:
            assert_never(action)


def move(case: Case, state: CaseState, scene_id: Id) -> CaseState:
    scene = case.scenes.get(scene_id)
    if scene is None or not holds(scene.available_when, state):
        raise RefusedError(f"scene '{scene_id}' is not open to Graves")
    if scene_id == state.scene:
        raise RefusedError(f"Graves is already in '{scene_id}'")
    until = state.closed.get(scene_id, 0)
    if until > state.clock:
        raise RefusedError(f"'{scene_id}' is closed to Graves until {clock_from_minutes(until)}")
    return spend(case, enter(state, scene_id), case.manifest.costs.move)


def enter(state: CaseState, scene_id: Id) -> CaseState:
    """Graves comes into a scene: a new search starts and any conversation ends."""
    return state.model_copy(
        update={
            "scene": scene_id,
            "visited": state.visited | {scene_id},
            "searches": 0,
            "talking_to": None,
            "persuasions": 0,
        }
    )


def examine(case: Case, state: CaseState, hotspot_id: Id) -> CaseState:
    """In a private room the owner may walk in first: the examination is cut short."""
    scene = case.scenes[state.scene]
    hotspot = scene.hotspot(hotspot_id)
    if hotspot is None or not holds(hotspot.available_when, state):
        raise RefusedError(f"there is no '{hotspot_id}' to examine here")
    if scene.risk is not None:
        state = state.model_copy(update={"searches": state.searches + 1})
        state, caught = chance(state, scene.risk.chance * state.searches)
        if caught:
            return thrown_out(spend(case, state, case.manifest.costs.examine), scene.risk)
    if hotspot_id not in state.examined:
        state = apply(hotspot.on_examine, state)
        state = state.model_copy(update={"examined": state.examined | {hotspot_id}})
    return spend(case, state, case.manifest.costs.examine)


def take(case: Case, state: CaseState, evidence_id: Id) -> CaseState:
    if evidence_id in state.notebook:
        raise RefusedError(f"'{evidence_id}' is already in the notebook")
    source = source_here(case, state, evidence_id)
    if source is None or source.id not in state.examined:
        raise RefusedError(f"examine the object that holds '{evidence_id}' here first")
    return collect(case, state, evidence_id)


def collect(case: Case, state: CaseState, evidence_id: Id) -> CaseState:
    """Put evidence into the notebook; its `on_collect` effects apply the first time only."""
    if evidence_id not in state.collected:
        state = apply(case.evidence[evidence_id].on_collect, state)
    return state.model_copy(
        update={
            "notebook": state.notebook | {evidence_id},
            "collected": state.collected | {evidence_id},
        }
    )


def put_back(case: Case, state: CaseState, evidence_id: Id) -> CaseState:
    if evidence_id not in state.notebook:
        raise RefusedError(f"'{evidence_id}' is not in the notebook")
    if source_here(case, state, evidence_id) is None:
        raise RefusedError(f"'{evidence_id}' can only go back where it was found")
    return state.model_copy(update={"notebook": state.notebook - {evidence_id}})


def source_here(case: Case, state: CaseState, evidence_id: Id) -> Hotspot | None:
    """The object in the current scene that holds this evidence, if Graves can see it now."""
    return next(
        (
            hotspot
            for hotspot in case.scenes[state.scene].hotspots
            if hotspot.evidence == evidence_id and holds(hotspot.available_when, state)
        ),
        None,
    )


def talk(case: Case, state: CaseState, line: Line) -> CaseState:
    """The tactic shifts trust and pressure first, so a press can unlock what it asks about.
    A rude line reveals nothing. Nor does a line that drops trust below the NPC's threshold:
    the NPC refuses to talk for a while."""
    npc = listener(case, state, line.npc)
    if line.topic is not None and not case.is_topic(line.topic):
        raise RefusedError(f"'{line.topic}' is not a topic of this case")
    state = conversation_with(case, state, line.npc)
    trust_before = state.trust[line.npc]
    state = with_tactic(state, line.npc, npc.tactics, line.tactic)
    trust = state.trust[line.npc]
    if trust < trust_before and trust < npc.tactics.refuse_below:
        return refuse(state, line.npc, npc.tactics.refuse_for)
    if line.topic is None or line.tactic == "rude":
        return state
    return reveal(case, state, line.npc, line.topic)


def present(case: Case, state: CaseState, shown: Presentation) -> CaseState:
    """Its `on_present` effects for this NPC apply the first time only."""
    listener(case, state, shown.npc)
    if shown.evidence not in state.notebook:
        raise RefusedError(f"'{shown.evidence}' is not in the notebook")
    state = conversation_with(case, state, shown.npc)
    if shown not in state.presented:
        reactions = case.evidence[shown.evidence].on_present
        effects = [effect for r in reactions if r.npc == shown.npc for effect in r.effects]
        state = apply(effects, state.model_copy(update={"presented": state.presented | {shown}}))
    return reveal(case, state, shown.npc, shown.evidence)


def listener(case: Case, state: CaseState, npc_id: Id) -> Npc:
    """The NPC, if Graves can talk to them here and now."""
    npc = case.npcs.get(npc_id)
    if npc is None or npc.scene != state.scene:
        raise RefusedError(f"'{npc_id}' is not here")
    until = state.refusing.get(npc_id, 0)
    if until > state.clock:
        raise RefusedError(f"'{npc_id}' refuses to talk until {clock_from_minutes(until)}")
    return npc


def conversation_with(case: Case, state: CaseState, npc_id: Id) -> CaseState:
    """Talking to someone new starts a conversation: it costs its minutes once, and persuasion
    works fully again. Moving to another scene ends the conversation."""
    if state.talking_to == npc_id:
        return state
    state = state.model_copy(update={"talking_to": npc_id, "persuasions": 0})
    return spend(case, state, case.manifest.costs.conversation)


def with_tactic(state: CaseState, npc_id: Id, tactics: Tactics, tactic: Tactic) -> CaseState:
    match tactic:
        case "ask":
            return state
        case "persuade":
            gain = tactics.persuade >> state.persuasions
            trust = shifted(state.trust, npc_id, gain)
            return state.model_copy(update={"trust": trust, "persuasions": state.persuasions + 1})
        case "press":
            trust = shifted(state.trust, npc_id, tactics.press.trust)
            pressure = shifted(state.pressure, npc_id, tactics.press.pressure)
            return state.model_copy(update={"trust": trust, "pressure": pressure})
        case "rude":
            return state.model_copy(update={"trust": shifted(state.trust, npc_id, tactics.rude)})
        case _:
            assert_never(tactic)


def refuse(state: CaseState, npc_id: Id, minutes: int) -> CaseState:
    refusing = {**state.refusing, npc_id: state.clock + minutes}
    return state.model_copy(update={"refusing": refusing, "talking_to": None, "persuasions": 0})


def reveal(case: Case, state: CaseState, npc_id: Id, topic: Id) -> CaseState:
    """Tell each unlocked fact on `topic` not told yet, in the order of the NPC file. A fact's
    effects apply once; its testimony goes into the notebook."""
    for fact in case.npcs[npc_id].facts:
        if fact.topic != topic or fact.id in state.revealed or not holds(fact.unlock, state):
            continue
        state = state.model_copy(update={"revealed": state.revealed | {fact.id}})
        state = apply(fact.effects, state)
        if fact.evidence is not None:
            state = collect(case, state, fact.evidence)
    return state


def answer(case: Case, state: CaseState, deal_id: Id, *, accepted: bool) -> CaseState:
    """Accept or decline a deal on offer, in a conversation with the NPC who offers it."""
    npc_id, deal = find_deal(case, deal_id)
    listener(case, state, npc_id)
    if deal_id in state.answered or not holds(deal.offered_when, state):
        raise RefusedError(f"'{npc_id}' is not offering '{deal_id}'")
    state = conversation_with(case, state, npc_id)
    state = state.model_copy(update={"answered": state.answered | {deal_id}})
    return apply(deal.on_accept if accepted else deal.on_decline, state)


def find_deal(case: Case, deal_id: Id) -> tuple[Id, Deal]:
    for npc_id, npc in case.npcs.items():
        for deal in npc.deals:
            if deal.id == deal_id:
                return npc_id, deal
    raise RefusedError(f"no deal '{deal_id}' in this case")


def accuse(case: Case, state: CaseState, accusation: Accusation) -> CaseState:
    if accusation.suspect != SUICIDE and accusation.suspect not in case.npcs:
        raise RefusedError(f"'{accusation.suspect}' is neither an NPC nor suicide")
    slots = accusation.slots()
    for role, evidence in slots.items():
        if evidence not in state.notebook:
            raise RefusedError(f"the {role}, '{evidence}', is not in the notebook")
    return state.model_copy(
        update={"accused": accusation.suspect, "cited": slots, "talking_to": None}
    )


def chance(state: CaseState, percent: int) -> tuple[CaseState, bool]:
    """Roll a chance of `percent` (100 or more always happens), reproducible from the seed."""
    rolls = state.rolls + 1
    happened = Random(f"{state.seed}:{rolls}").random() * 100 < percent
    return state.model_copy(update={"rolls": rolls}), happened


def thrown_out(state: CaseState, risk: SearchRisk) -> CaseState:
    """The owner puts Graves out, trusts him less and keeps the room closed for a while."""
    closed = {**state.closed, state.scene: state.clock + risk.closed_for}
    trust = shifted(state.trust, risk.owner, risk.trust)
    return enter(state, risk.exit).model_copy(update={"closed": closed, "trust": trust})


def spend(case: Case, state: CaseState, minutes: int) -> CaseState:
    return state.model_copy(update={"clock": case.manifest.later(state.clock, minutes)})
