import json
import os
import sys
from collections.abc import AsyncIterator, Mapping
from pathlib import Path
from typing import cast

import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.exceptions import ToolError
from langchain_core.runnables import RunnableConfig

from harrow.agents.graph import first_turn_state, turn_graph
from harrow.agents.turn import TurnContext
from harrow.engine.actions import Line, PutBack, Talk, act
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.engine.conditions import holds
from harrow.engine.state import CaseState
from harrow.engine.values import Id
from harrow.game import Game, Games
from harrow.mcp_server.console import FactView, SavedGame
from harrow.mcp_server.server import gm_server
from harrow.paths import CASES_DIR
from harrow.saves import Saves, open_saves
from harrow.telemetry.store import open_telemetry

pytestmark = pytest.mark.anyio

type Row = dict[str, object]

MANOR = Path(__file__).parent / "cases" / "manor"
GREYHALLOW = CASES_DIR / "01_greyhallow"
READ_TOOLS = {"list_games", "get_case_state", "list_unlocked_facts", "check_evidence"}
WRITE_TOOLS = {"give_evidence", "set_flag"}
TOOLS = READ_TOOLS | {"get_notebook"} | WRITE_TOOLS
HS = "from harrow.cli import main; raise SystemExit(main())"


@pytest.fixture(scope="module")
def manor() -> Case:
    return load_case(MANOR)


@pytest.fixture(scope="module")
def greyhallow() -> Case:
    return load_case(GREYHALLOW)


@pytest.fixture
async def saves() -> AsyncIterator[Saves]:
    async with open_saves(":memory:") as opened:
        yield opened


async def saved(saves: Saves, case: Case, state: CaseState) -> str:
    """A playthrough whose latest checkpoint holds `state`, as if a turn had just ended."""
    thread_id = await saves.new_thread(case.manifest.id)
    turn = first_turn_state(case, state.seed)
    turn["state"] = state.model_dump(mode="json")
    config: RunnableConfig = {"configurable": {"thread_id": thread_id}}
    await turn_graph(saves.checkpointer).aupdate_state(config, dict(turn), as_node="finalize")
    return thread_id


async def call(saves: Saves, cases: Mapping[Id, Case], tool: str, **arguments: object) -> object:
    """The tool's structured result: a JSON object, or the list a `result` key wraps."""
    async with Client(gm_server(saves, cases)) as client:
        result = await client.call_tool(tool, arguments)
    content = result.structured_content
    assert content is not None
    return content["result"] if set(content) == {"result"} else content


async def one(saves: Saves, case: Case, tool: str, **arguments: object) -> Row:
    return cast(Row, await call(saves, {case.manifest.id: case}, tool, **arguments))


async def rows(saves: Saves, case: Case, tool: str, **arguments: object) -> list[Row]:
    return cast(list[Row], await call(saves, {case.manifest.id: case}, tool, **arguments))


async def checkpoints(saves: Saves, thread_id: str) -> int:
    config: RunnableConfig = {"configurable": {"thread_id": thread_id}}
    return len([state async for state in turn_graph(saves.checkpointer).aget_state_history(config)])


async def continued(saves: Saves, case: Case) -> Game:
    """The game `play-text --continue` would play on with."""
    game = await Games(TurnContext(case), saves).last()
    assert game is not None
    return game


def told_the_lie(case: Case) -> CaseState:
    moved = case.first_state().model_copy(update={"scene": "pantry"})
    return act(case, moved, Talk(talk=Line(npc="widow", topic="the_night")))


async def test_the_server_has_the_read_and_write_tools(saves: Saves, manor: Case) -> None:
    async with Client(gm_server(saves, {"manor": manor})) as client:
        tools = {tool.name for tool in await client.list_tools()}

    assert tools == TOOLS


async def test_list_games_shows_the_saved_playthroughs(saves: Saves, manor: Case) -> None:
    playing = await saved(saves, manor, manor.first_state())
    over = await saved(saves, manor, manor.first_state().model_copy(update={"accused": "widow"}))
    await saves.new_thread("manor")  # started, no turn played yet
    await saves.new_thread("other_case")  # a case the console has not loaded

    games = await rows(saves, manor, "list_games")

    assert [(game["thread_id"], game["over"], game["waiting_on"]) for game in games] == [
        (playing, False, None),
        (over, True, None),
    ]
    assert all(game["case"] == "manor" and game["saved_at"] for game in games)


async def test_get_case_state_reads_the_latest_checkpoint(saves: Saves, manor: Case) -> None:
    state = told_the_lie(manor).model_copy(
        update={"notebook": frozenset({"butler_testimony"}), "broken": frozenset({"slept_lie"})}
    )
    thread_id = await saved(saves, manor, state)

    view = await one(saves, manor, "get_case_state", thread_id=thread_id)

    assert view["scene"] == "pantry"
    assert view["clock"] == "08:15"  # 08:00 and 15 minutes of conversation
    assert view["notebook"] == ["butler_testimony"]
    assert view["caught_lies"] == ["slept_lie"]
    assert view["talking_to"] == "widow"
    assert view["ending"] is None


async def test_get_case_state_names_the_ending_once_the_case_is_over(
    saves: Saves, manor: Case
) -> None:
    over = manor.first_state().model_copy(update={"accused": "widow"})
    thread_id = await saved(saves, manor, over)

    view = await one(saves, manor, "get_case_state", thread_id=thread_id)

    assert view["ending"] == manor.ending(over).id


async def test_list_unlocked_facts_shows_only_what_the_npc_would_tell(
    saves: Saves, manor: Case
) -> None:
    thread_id = await saved(saves, manor, told_the_lie(manor))

    facts = await rows(saves, manor, "list_unlocked_facts", thread_id=thread_id, npc_id="widow")

    assert [(fact["id"], fact["told"], fact["lie"]) for fact in facts] == [
        ("slept_lie", True, True)  # bought_poison stays locked
    ]


async def test_check_evidence_says_where_it_is_found(saves: Saves, manor: Case) -> None:
    thread_id = await saved(saves, manor, manor.first_state())

    receipt = await one(saves, manor, "check_evidence", thread_id=thread_id, evidence_id="receipt")
    testimony = await one(
        saves, manor, "check_evidence", thread_id=thread_id, evidence_id="butler_testimony"
    )

    assert receipt["found_at"] == ["library/drawer"]
    assert receipt["in_notebook"] is False
    assert receipt["name"] == manor.texts["en"]["evidence.receipt.name"]
    assert testimony["found_at"] == ["hobbs/saw_widow"]


async def test_get_notebook_marks_a_caught_lie_with_graves_thought(
    saves: Saves, manor: Case
) -> None:
    state = told_the_lie(manor).model_copy(update={"broken": frozenset({"slept_lie"})})
    thread_id = await saved(saves, manor, state)

    notebook = await one(saves, manor, "get_notebook", thread_id=thread_id)

    assert notebook["statements"] == [
        {
            "npc": "widow",
            "fact": "slept_lie",
            "text": manor.texts["en"]["npcs.widow.facts.slept_lie.notebook"],
            "caught": True,
            "thought": manor.texts["en"]["npcs.widow.facts.slept_lie.broken"],
        }
    ]


@pytest.mark.parametrize(
    ("tool", "arguments", "reason"),
    [
        ("get_case_state", {"thread_id": "manor-99"}, "no saved game 'manor-99'"),
        ("list_unlocked_facts", {"npc_id": "cook"}, "no NPC 'cook'"),
        ("check_evidence", {"evidence_id": "letter"}, "no evidence 'letter'"),
    ],
)
async def test_an_unknown_id_is_a_tool_error(
    saves: Saves, manor: Case, tool: str, arguments: Row, reason: str
) -> None:
    thread_id = await saved(saves, manor, manor.first_state())

    with pytest.raises(ToolError, match=reason):
        await call(saves, {"manor": manor}, tool, **({"thread_id": thread_id} | arguments))


async def test_no_read_tool_gives_away_a_locked_fact(saves: Saves, greyhallow: Case) -> None:
    start = greyhallow.first_state()
    thread_id = await saved(saves, greyhallow, start)
    cases = {"greyhallow": greyhallow}
    outputs = [
        await call(saves, cases, "list_games"),
        await call(saves, cases, "get_case_state", thread_id=thread_id),
        await call(saves, cases, "get_notebook", thread_id=thread_id),
    ]
    for npc_id in greyhallow.npcs:
        outputs.append(
            await call(saves, cases, "list_unlocked_facts", thread_id=thread_id, npc_id=npc_id)
        )
    for evidence_id in greyhallow.evidence:
        outputs.append(
            await call(saves, cases, "check_evidence", thread_id=thread_id, evidence_id=evidence_id)
        )
    said = json.dumps(outputs, ensure_ascii=False)
    english = greyhallow.texts["en"]

    locked = [
        (npc_id, fact)
        for npc_id, npc in greyhallow.npcs.items()
        for fact in npc.facts
        if not holds(fact.unlock, start)
    ]
    assert locked
    for npc_id, fact in locked:
        assert json.dumps(fact.knowledge, ensure_ascii=False)[1:-1] not in said, fact.id
        notebook = english[f"npcs.{npc_id}.facts.{fact.id}.notebook"]
        assert json.dumps(notebook, ensure_ascii=False)[1:-1] not in said, fact.id


async def test_given_evidence_is_in_the_checkpoint_the_game_plays_on_from(
    saves: Saves, manor: Case
) -> None:
    start = manor.first_state()
    thread_id = await saved(saves, manor, start)
    before = await checkpoints(saves, thread_id)

    granted = await one(
        saves, manor, "give_evidence", thread_id=thread_id, evidence_id="poisoned_decanter"
    )
    game = await continued(saves, manor)
    state = await game.state()

    assert await checkpoints(saves, thread_id) == before + 1
    assert granted["state"] == await one(saves, manor, "get_case_state", thread_id=thread_id)
    assert state.notebook == {"poisoned_decanter"}
    assert state.trust["hobbs"] == start.trust["hobbs"] - 10  # its on_collect effect
    assert state.clock == start.clock
    outcome = await game.play(PutBack(put_back="poisoned_decanter"))
    assert outcome.refused is None
    assert outcome.after.notebook == frozenset()


async def test_given_evidence_catches_the_lie_it_breaks(saves: Saves, manor: Case) -> None:
    thread_id = await saved(saves, manor, told_the_lie(manor))

    granted = await one(
        saves, manor, "give_evidence", thread_id=thread_id, evidence_id="butler_testimony"
    )
    notebook = await one(saves, manor, "get_notebook", thread_id=thread_id)

    assert granted["caught_lies"] == ["slept_lie"]
    assert [line["caught"] for line in cast(list[Row], notebook["statements"])] == [True]


async def test_a_repeated_grant_writes_nothing_until_the_game_moves_on(
    saves: Saves, manor: Case
) -> None:
    thread_id = await saved(saves, manor, manor.first_state())
    grant = {"thread_id": thread_id, "evidence_id": "poisoned_decanter"}

    first = await one(saves, manor, "give_evidence", **grant)
    written = await checkpoints(saves, thread_id)
    repeated = await one(saves, manor, "give_evidence", **grant)

    assert repeated == first
    assert await checkpoints(saves, thread_id) == written
    await (await continued(saves, manor)).play(PutBack(put_back="poisoned_decanter"))
    again = await one(saves, manor, "give_evidence", **grant)
    assert again["checkpoint_id"] != first["checkpoint_id"]
    assert cast(Row, again["state"])["notebook"] == ["poisoned_decanter"]


async def test_a_flag_that_opens_a_deal_makes_the_game_ask_about_it(
    saves: Saves, manor: Case
) -> None:
    with_the_widow = manor.first_state().model_copy(update={"scene": "pantry"})
    thread_id = await saved(saves, manor, with_the_widow)

    await one(saves, manor, "set_flag", thread_id=thread_id, flag="widow_confessed")
    games = await rows(saves, manor, "list_games")
    game = await continued(saves, manor)

    assert games[0]["waiting_on"] == "deal"
    assert await game.question() == {"kind": "deal", "npc": "widow", "deal": "quiet_settlement"}
    written = await checkpoints(saves, thread_id)
    with pytest.raises(ToolError, match="waits on a deal"):
        await one(saves, manor, "give_evidence", thread_id=thread_id, evidence_id="receipt")
    assert await checkpoints(saves, thread_id) == written


@pytest.mark.parametrize(
    ("tool", "arguments", "changes", "reason"),
    [
        ("give_evidence", {"evidence_id": "letter"}, {}, "no evidence 'letter'"),
        (
            "give_evidence",
            {"evidence_id": "receipt"},
            {"notebook": frozenset({"receipt"})},
            "already in the notebook",
        ),
        ("set_flag", {"flag": "secret"}, {}, "no effect of the case sets the flag 'secret'"),
        ("set_flag", {"flag": "found_key"}, {"flags": frozenset({"found_key"})}, "already set"),
        ("give_evidence", {"evidence_id": "receipt"}, {"accused": "widow"}, "the case is over"),
    ],
)
async def test_a_refused_grant_writes_nothing(
    saves: Saves, manor: Case, tool: str, arguments: Row, changes: Row, reason: str
) -> None:
    thread_id = await saved(saves, manor, manor.first_state().model_copy(update=changes))
    before = await checkpoints(saves, thread_id)

    with pytest.raises(ToolError, match=reason):
        await call(saves, {"manor": manor}, tool, **({"thread_id": thread_id} | arguments))

    assert await checkpoints(saves, thread_id) == before


async def test_every_call_is_audited_with_the_reason_of_a_refusal(
    saves: Saves, manor: Case
) -> None:
    thread_id = await saved(saves, manor, manor.first_state())
    store = open_telemetry(":memory:")

    async with Client(gm_server(saves, {"manor": manor}, store)) as client:
        await client.call_tool("list_games", {})
        await client.call_tool("give_evidence", {"thread_id": thread_id, "evidence_id": "receipt"})
        with pytest.raises(ToolError):
            await client.call_tool("set_flag", {"thread_id": thread_id, "flag": "secret"})
    events = store.connection.execute("SELECT thread_id, kind, data FROM events ORDER BY id")
    audited = [(thread, kind, json.loads(data)) for thread, kind, data in events]
    store.close()

    assert [(thread, kind, data["tool"], data["allowed"]) for thread, kind, data in audited] == [
        ("gm", "gm_tool", "list_games", True),
        (thread_id, "gm_tool", "give_evidence", True),
        (thread_id, "gm_tool", "set_flag", False),
    ]
    assert audited[2][2]["arguments"] == {"thread_id": thread_id, "flag": "secret"}
    assert "no effect of the case sets the flag 'secret'" in audited[2][2]["reason"]


async def test_the_guard_withholds_an_answer_that_holds_a_locked_fact(
    saves: Saves, manor: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    def every_fact(game: SavedGame, npc_id: str) -> list[FactView]:
        return [
            FactView(
                id=fact.id,
                topic=fact.topic,
                knowledge=fact.knowledge,
                told=False,
                lie=False,
                caught=False,
            )
            for fact in game.case.npcs[npc_id].facts
        ]

    monkeypatch.setattr("harrow.mcp_server.server.unlocked_facts", every_fact)
    thread_id = await saved(saves, manor, manor.first_state())

    with pytest.raises(ToolError, match="would give away a locked fact"):
        await call(
            saves, {"manor": manor}, "list_unlocked_facts", thread_id=thread_id, npc_id="widow"
        )


async def test_hs_gm_serves_the_console_over_stdio(tmp_path: Path, manor: Case) -> None:
    saves_file, telemetry = tmp_path / "saves.sqlite", tmp_path / "telemetry.sqlite"
    async with open_saves(saves_file) as opened:
        thread_id = await saved(opened, manor, manor.first_state())
    arguments = ["--cases", str(MANOR.parent), "--saves", str(saves_file)]
    arguments += ["--telemetry", str(telemetry), "--no-telemetry"]
    transport = StdioTransport(sys.executable, ["-c", HS, "gm", *arguments], env=dict(os.environ))

    async with Client(transport) as client:
        tools = {tool.name for tool in await client.list_tools()}
        games = (await client.call_tool("list_games", {})).structured_content

    assert tools == TOOLS
    assert games is not None
    assert [game["thread_id"] for game in games["result"]] == [thread_id]
    assert not telemetry.exists()
