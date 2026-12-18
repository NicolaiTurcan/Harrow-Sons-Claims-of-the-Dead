import json
from collections.abc import AsyncIterator, Mapping
from pathlib import Path
from typing import cast

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from langchain_core.runnables import RunnableConfig

from harrow.agents.graph import first_turn_state, turn_graph
from harrow.engine.actions import Line, Talk, act
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.engine.conditions import holds
from harrow.engine.state import CaseState
from harrow.engine.values import Id
from harrow.mcp_server.server import gm_server
from harrow.paths import CASES_DIR
from harrow.saves import Saves, open_saves

pytestmark = pytest.mark.anyio

type Row = dict[str, object]

MANOR = Path(__file__).parent / "cases" / "manor"
GREYHALLOW = CASES_DIR / "01_greyhallow"
READ_TOOLS = {"list_games", "get_case_state", "list_unlocked_facts", "check_evidence"}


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


def told_the_lie(case: Case) -> CaseState:
    moved = case.first_state().model_copy(update={"scene": "pantry"})
    return act(case, moved, Talk(talk=Line(npc="widow", topic="the_night")))


async def test_the_server_has_the_read_tools(saves: Saves, manor: Case) -> None:
    async with Client(gm_server(saves, {"manor": manor})) as client:
        tools = {tool.name for tool in await client.list_tools()}

    assert READ_TOOLS | {"get_notebook"} <= tools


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
