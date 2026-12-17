"""The events of a turn, read from its `Outcome` after the graph ran, and the recording of them.

Events come from what a turn did, not from a node of the graph: a node runs again when the game
resumes after a question, but `Game.run` returns once per run, and the run that answers the
question reports only the answer. So no event is written twice.
"""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import Tracer
from pydantic import JsonValue

from harrow.agents.turn import action_json
from harrow.engine.actions import Accept, Accuse, Decline, Examine, Present, Talk
from harrow.engine.cases.schema import Case
from harrow.engine.notebook import broken_now
from harrow.engine.state import CaseState
from harrow.telemetry.store import Event, Session, TelemetryStore

if TYPE_CHECKING:
    from harrow.game import Outcome

type Data = dict[str, JsonValue]


def turn_events(case: Case, outcome: Outcome) -> list[Event]:
    """What happened in the turn, in the order the player sees it."""
    events = understood_events(outcome)
    if outcome.refused is not None:
        kind = None if outcome.action is None else next(iter(action_json(outcome.action)))
        return [*events, Event(kind="refused", data={"action": kind, "reason": outcome.refused})]
    if outcome.action is not None:
        events += action_events(outcome)
    events += change_events(case, outcome)
    return events


def understood_events(outcome: Outcome) -> list[Event]:
    """How a free line was read, and the guard it set off."""
    understood = outcome.understood
    if understood is None:
        return []
    events = [
        Event(
            kind="intent",
            data={
                "intent": understood["intent"],
                "confidence": round(understood["confidence"], 3),
                "topic": understood["topic"],
                "suspect": understood["suspect"],
                "source": understood["source"],
                "ms": round(understood["seconds"] * 1000, 1),
            },
        )
    ]
    if understood["intent"] == "injection":
        npc = outcome.before.talking_to
        events.append(Event(kind="guard_trigger", data={"guard": "injection", "npc": npc}))
    return events


def action_events(outcome: Outcome) -> list[Event]:
    before, after = outcome.before, outcome.after
    match outcome.action:
        case Examine(examine=hotspot):
            data: Data = {
                "hotspot": hotspot,
                "scene": before.scene,
                "first": hotspot not in before.examined,
                "caught": after.scene != before.scene,
            }
            return [Event(kind="examine", data=data)]
        case Talk() | Present() as said:
            return dialogue_events(outcome, said)
        case Accept(accept=deal) | Decline(decline=deal):
            accepted = isinstance(outcome.action, Accept)
            return [Event(kind="deal_decision", data={"deal": deal, "accepted": accepted})]
        case Accuse(accuse=accusation) if after.accused is not None and before.accused is None:
            data = {"suspect": accusation.suspect, **accusation.slots()}
            return [Event(kind="accusation", data=data)]
        case _:
            return []


def dialogue_events(outcome: Outcome, said: Talk | Present) -> list[Event]:
    """A line or evidence shown: the engine's turn on it, the words and the NPC's reply."""
    before, after = outcome.before, outcome.after
    if isinstance(said, Talk):
        npc, tactic, topic, shown = said.talk.npc, said.talk.tactic, said.talk.topic, None
    else:
        npc, tactic, topic, shown = said.present.npc, None, None, said.present.evidence
    reply = outcome.reply
    lore = reply["lore"] if reply is not None else None
    data: Data = {
        "npc": npc,
        "tactic": tactic,
        "topic": topic,
        "shown": shown,
        "revealed": list[JsonValue](sorted(after.revealed - before.revealed)),
        "trust": after.trust[npc] - before.trust[npc],
        "pressure": after.pressure[npc] - before.pressure[npc],
        "refuses": after.refusing.get(npc, 0) > before.refusing.get(npc, 0),
        "words": outcome.words,
        "reply": reply["text"] if reply is not None else None,
        "emotion": reply["emotion"] if reply is not None else None,
        "fixed_line": reply is not None and reply["failure"] is not None,
        "route": lore["route"] if lore is not None else None,
        "lore_used": len(lore["used"]) if lore is not None else 0,
    }
    events = [Event(kind="dialogue_turn", data=data)]
    if reply is not None and reply["retries"] > 0:
        retried: Data = {
            "npc": npc,
            "retries": reply["retries"],
            "fixed_line": reply["failure"] is not None,
        }
        events.append(Event(kind="validator_retry", data=retried))
    return events


def change_events(case: Case, outcome: Outcome) -> list[Event]:
    """What changed in the state, whatever the action: a scene, the notebook, a lie caught, the
    end."""
    before, after = outcome.before, outcome.after
    events: list[Event] = []
    if after.scene != before.scene:
        thrown_out = isinstance(outcome.action, Examine)
        data: Data = {"scene": after.scene, "from": before.scene, "thrown_out": thrown_out}
        events.append(Event(kind="scene_enter", data=data))
    events += [
        Event(kind="evidence_found", data={"evidence": found, "again": found in before.collected})
        for found in sorted(after.notebook - before.notebook)
    ]
    events += [
        Event(kind="evidence_returned", data={"evidence": returned})
        for returned in sorted(before.notebook - after.notebook)
    ]
    events += [
        Event(kind="lie_broken", data={"npc": lie.npc, "fact": lie.fact})
        for lie in broken_now(case, before, after)
    ]
    if case.is_over(after) and not case.is_over(before):
        events.append(Event(kind="ending", data=ending_data(case, after)))
    return events


def ending_data(case: Case, state: CaseState) -> Data:
    return {
        "ending": case.ending(state).id,
        "accused": state.accused,
        "clock": state.clock,
        "evidence": len(state.collected),
        "facts": len(state.revealed),
        "lies_broken": len(state.broken),
    }


@dataclass
class Telemetry:
    """Where a run of the game records: spans through `provider`, sessions and events in `store`.
    Whoever opened it closes it, after the last turn."""

    store: TelemetryStore
    provider: TracerProvider
    profile: str | None = None
    chat_model: str | None = None
    embedding_model: str | None = None
    sessions: dict[str, int] = field(default_factory=dict[str, int])
    """The session of each playthrough played in this run."""

    @property
    def tracer(self) -> Tracer:
        return self.provider.get_tracer("harrow")

    def start(
        self, case: Case, language: str, thread_id: str, turn: int, loaded_from: str | None
    ) -> None:
        """A session for a playthrough started, loaded or continued."""
        session = Session(
            thread_id=thread_id,
            case_id=case.manifest.id,
            language=language,
            profile=self.profile,
            chat_model=self.chat_model,
            embedding_model=self.embedding_model,
            loaded_from=loaded_from,
        )
        session_id = self.store.start_session(session)
        if session_id is None:
            return
        self.sessions[thread_id] = session_id
        self.add(thread_id, turn, [Event(kind="session_start")])

    def record(self, case: Case, thread_id: str, outcome: Outcome) -> None:
        self.add(thread_id, outcome.turn, turn_events(case, outcome))

    def add(self, thread_id: str, turn: int, events: list[Event]) -> None:
        session_id = self.sessions.get(thread_id)
        if session_id is not None and events:
            self.store.add_events(session_id, thread_id, turn, events)

    def close(self) -> None:
        """Write the last spans, then close the file."""
        self.provider.shutdown()
        self.store.close()
