import json
import logging
import math
import re
import zlib
from collections.abc import Sequence
from pathlib import Path

import httpx2
import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.evals import LoreQuestion, QuestionKind, read_lore_questions
from harrow.knowledge.chunks import lore_chunks, visible_to
from harrow.knowledge.index import Hit, LoreIndex, build_index, chroma_client
from harrow.knowledge.retrieval import (
    LORE_TOKENS,
    THRESHOLD,
    LoreSearch,
    open_lore_search,
    within_budget,
)
from harrow.knowledge.rewrite import QueryRewriter
from harrow.knowledge.scoring import (
    Searched,
    below,
    best_threshold,
    mean_reciprocal_rank,
    recall,
    search_all,
)
from harrow.llm import PROFILES, LLMClient, LLMConfig, LLMUnavailableError
from harrow.paths import CASES_DIR

pytestmark = pytest.mark.anyio

MANOR = Path(__file__).parent / "cases" / "manor"
CASES = sorted(path for path in CASES_DIR.iterdir() if (path / "lore").is_dir())
DIMENSIONS = 256
PANTRY = "The pantry is off the kitchen. Hobbs keeps the house keys on a hook by the door."
SERVICE = "Hobbs has been butler at the Manor for twenty years and sleeps above the pantry."


class FakeEmbedder:
    """Words hashed into a vector: texts that share words are close. Keeps what it embeds;
    `down` makes it fail like a server that went away."""

    def __init__(self) -> None:
        self.texts: list[str] = []
        self.down = False

    async def __call__(self, texts: Sequence[str]) -> list[list[float]]:
        if self.down:
            raise LLMUnavailableError("No model server is running.")
        self.texts += texts
        return [vector(text.rpartition("Query:")[2]) for text in texts]


def vector(text: str) -> list[float]:
    values = [0.0] * DIMENSIONS
    for word in re.findall(r"\w+", text.casefold()):
        values[zlib.crc32(word.encode()) % DIMENSIONS] += 1.0
    norm = math.sqrt(sum(value * value for value in values)) or 1.0
    return [value / norm for value in values]


def case_at(folder: Path) -> Case:
    return load_case(folder)


async def manor_index(embed: FakeEmbedder | None = None) -> LoreIndex:
    return await build_index(case_at(MANOR), embed or FakeEmbedder(), "fake", cache_dir=None)


# ---------------------------------------------------------------- chunks


@pytest.mark.parametrize("folder", CASES, ids=lambda folder: folder.name)
def test_every_lore_section_becomes_exactly_one_chunk(folder: Path) -> None:
    case = case_at(folder)

    chunks = lore_chunks(case)

    expected = [
        (lore.name, heading, lore.visibility)
        for lore in case.lore
        for heading, _ in lore.sections()
        if heading
    ]
    assert [(chunk.file, chunk.section, chunk.visibility) for chunk in chunks] == expected
    assert len({chunk.id for chunk in chunks}) == len(chunks)
    for chunk in chunks:
        assert chunk.metadata() == {
            "case": case.manifest.id,
            "visibility": chunk.visibility,
            "file": chunk.file,
            "section": chunk.section,
        }
        assert "##" not in chunk.text


def test_a_chunk_starts_with_its_file_title_and_section() -> None:
    chunks = lore_chunks(case_at(MANOR))

    pantry = next(chunk for chunk in chunks if chunk.section == "The pantry")

    assert pantry.text == f"The Manor: The pantry\n{PANTRY}"


# ---------------------------------------------------------------- the visibility filter


@pytest.mark.parametrize("folder", [*CASES, MANOR], ids=lambda folder: folder.name)
async def test_no_npc_ever_gets_another_npcs_private_lore(folder: Path) -> None:
    case = case_at(folder)
    index = await build_index(case, FakeEmbedder(), "fake", cache_dir=None)
    chunks = lore_chunks(case)

    for npc_id in case.npcs:
        for chunk in chunks:  # each chunk's own text is the strongest query for it
            hits = await index.search(chunk.text, npc_id, limit=3)

            assert {hit.chunk.visibility for hit in hits} <= set(visible_to(npc_id))
            if chunk.visibility in visible_to(npc_id):
                assert hits[0].chunk == chunk


def test_chroma_never_calls_home() -> None:
    assert chroma_client().get_settings().anonymized_telemetry is False


# ---------------------------------------------------------------- the vector cache


async def test_vectors_are_cached_and_only_an_edited_section_is_embedded_again(
    tmp_path: Path,
) -> None:
    case = case_at(MANOR)
    first, second, third = FakeEmbedder(), FakeEmbedder(), FakeEmbedder()

    await build_index(case, first, "fake", cache_dir=tmp_path)
    await build_index(case, second, "fake", cache_dir=tmp_path)
    edited = load_case(copy_with(MANOR, tmp_path / "manor", "sleeps above", "sleeps beside"))
    await build_index(edited, third, "fake", cache_dir=tmp_path)

    assert len(first.texts) == len(lore_chunks(case))
    assert second.texts == []
    assert len(third.texts) == 1
    assert "sleeps beside the pantry" in third.texts[0]


async def test_another_model_gets_its_own_vectors(tmp_path: Path) -> None:
    case = case_at(MANOR)
    embed = FakeEmbedder()

    await build_index(case, FakeEmbedder(), "fake", cache_dir=tmp_path)
    await build_index(case, embed, "another", cache_dir=tmp_path)

    assert len(embed.texts) == len(lore_chunks(case))


async def test_a_broken_cache_is_ignored(tmp_path: Path) -> None:
    case = case_at(MANOR)
    await build_index(case, FakeEmbedder(), "fake", cache_dir=tmp_path)
    for cache in tmp_path.iterdir():
        cache.write_text("{not json", encoding="utf-8")
    embed = FakeEmbedder()

    index = await build_index(case, embed, "fake", cache_dir=tmp_path)

    assert len(embed.texts) == len(lore_chunks(case))
    assert (await index.search(PANTRY, "widow", limit=1))[0].chunk.section == "The pantry"


def copy_with(source: Path, target: Path, old: str, new: str) -> Path:
    for path in source.rglob("*"):
        if path.is_file():
            copy = target / path.relative_to(source)
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(path.read_bytes())
    lore = target / "lore" / "hobbs.md"
    lore.write_text(lore.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
    return target


# ---------------------------------------------------------------- routing and critique


class Rewriter:
    def __init__(self, query: str | None) -> None:
        self.query = query
        self.calls: list[tuple[str, list[str]]] = []

    async def __call__(self, words: str, recent: Sequence[str]) -> str | None:
        self.calls.append((words, list(recent)))
        return self.query


@pytest.mark.parametrize("words", ["Good morning, sir.", "Thank you.", "Danke schön!", "Yes."])
async def test_small_talk_goes_direct_without_a_search(words: str) -> None:
    embed = FakeEmbedder()
    search = LoreSearch(await manor_index(embed), Rewriter(PANTRY))
    embed.texts.clear()

    lore = await search.find("hobbs", words)

    assert (lore.route, lore.hits, embed.texts) == ("direct", (), [])


async def test_a_strong_hit_is_used_without_asking_the_model() -> None:
    rewrite = Rewriter("unused")
    search = LoreSearch(await manor_index(), rewrite, threshold=0.9)

    lore = await search.find("hobbs", PANTRY)

    assert lore.route == "retrieve"
    assert lore.hits[0].chunk.section == "The pantry"
    assert rewrite.calls == []


async def test_a_weak_hit_makes_the_model_rewrite_the_query_once() -> None:
    rewrite = Rewriter(PANTRY)
    search = LoreSearch(await manor_index(), rewrite, threshold=0.9)

    lore = await search.find(
        "hobbs", "And where are they kept?", about="keys", recent=["Graves: The keys?"]
    )

    assert lore.route == "iterative"
    assert lore.queries == ("And where are they kept? (keys)", PANTRY)
    assert rewrite.calls == [("And where are they kept? (keys)", ["Graves: The keys?"])]
    assert lore.hits[0].chunk.section == "The pantry"


async def test_still_weak_after_two_searches_means_no_lore() -> None:
    rewrite = Rewriter("the weather in Peru")
    embed = FakeEmbedder()
    search = LoreSearch(await manor_index(embed), rewrite, threshold=0.9)
    embed.texts.clear()

    lore = await search.find("hobbs", "What did the vicar preach on Sunday?")

    assert (lore.route, lore.hits) == ("iterative", ())
    assert lore.best is not None
    assert lore.best < 0.9
    assert len(embed.texts) == 2  # two searches, no more
    assert len(rewrite.calls) == 1


async def test_a_failed_rewrite_ends_the_search() -> None:
    search = LoreSearch(await manor_index(), Rewriter(None), threshold=0.9)

    lore = await search.find("hobbs", "What did the vicar preach on Sunday?")

    assert (lore.route, lore.hits) == ("retrieve", ())


def test_lore_stays_within_its_token_budget() -> None:
    chunk = lore_chunks(case_at(MANOR))[0]
    long = Hit(type(chunk)(**{**chunk.__dict__, "text": "word " * LORE_TOKENS * 2}), 0.9)
    short = Hit(chunk, 0.8)

    assert within_budget([long, short]) == (long,)  # the best one always, even if long
    assert within_budget([short, short, short, short]) == (short, short, short, short)


# ---------------------------------------------------------------- without the embedding model


async def test_without_the_embedding_model_an_npc_gets_no_lore_and_a_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    embed = FakeEmbedder()
    search = LoreSearch(await manor_index(embed), Rewriter(PANTRY))
    embed.down = True  # the server went away after the start

    with caplog.at_level(logging.WARNING):
        lore = await search.find("hobbs", "Where are the keys kept?")

    assert lore.hits == ()
    assert "No model server is running." in caplog.text


async def test_without_an_embedding_server_at_the_start_the_npcs_talk_without_lore(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def refuse_connection(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("connection refused", request=request)

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(refuse_connection))
    embedder = LLMClient(LLMConfig(base_url="http://model.test/v1"), http_client=http)

    with caplog.at_level(logging.WARNING):
        search = await open_lore_search(case_at(MANOR), embedder, None, cache_dir=None)

    assert search is None
    assert "talk without lore" in caplog.text


async def test_open_lore_search_loads_the_embedding_model_before_the_first_line() -> None:
    sent: list[list[str]] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        texts = json.loads(request.content)["input"]
        sent.append(texts)
        data = [
            {"object": "embedding", "index": number, "embedding": vector(text)}
            for number, text in enumerate(texts)
        ]
        return httpx2.Response(200, json={"object": "list", "data": data, "model": "m"})

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(answer))
    embedder = LLMClient(LLMConfig(base_url="http://model.test/v1"), http_client=http)

    search = await open_lore_search(case_at(MANOR), embedder, None, cache_dir=None)

    assert search is not None
    assert sum(len(texts) for texts in sent) == len(lore_chunks(case_at(MANOR))) + 1
    assert sent[-1][0].startswith("Instruct: ")


# ---------------------------------------------------------------- the query rewrite


def answering(reply: dict[str, str] | Exception) -> FunctionModel:
    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if isinstance(reply, Exception):
            raise reply
        return ModelResponse(parts=[TextPart(json.dumps(reply))])

    return FunctionModel(respond, profile={"supports_json_schema_output": True})


@pytest.mark.parametrize(
    "written", ["where Hobbs keeps the house keys", '"where Hobbs keeps the house keys"}']
)
async def test_the_model_rewrites_the_line_into_a_clean_query(written: str) -> None:
    rewrite = QueryRewriter(answering({"query": written}))

    query = await rewrite("Where does he keep them?", ["Graves: Hobbs has the keys?"])

    assert query == "where Hobbs keeps the house keys"


async def test_a_rewrite_that_fails_gives_none() -> None:
    rewrite = QueryRewriter(answering({"wrong": "shape"}))

    assert await rewrite("Where does he keep them?", []) is None


# ---------------------------------------------------------------- the eval set


def searched(kind: QuestionKind, best: float, found: Sequence[str] = ()) -> Searched:
    expected = ["house.md: The pantry"] if kind == "answerable" else []
    question = LoreQuestion(
        id="q", case="c", npc="hobbs", lang="en", kind=kind, text="?", expected=expected
    )
    return Searched(question, tuple(found), best, leaked=False)


def test_recall_and_mrr_count_where_the_expected_section_ranks() -> None:
    results = [
        searched("answerable", 0.8, ["house.md: The pantry", "x", "y"]),
        searched("answerable", 0.7, ["x", "house.md: The pantry", "y"]),
        searched("answerable", 0.6, ["x", "y", "z"]),
        searched("unanswerable", 0.3, ["x"]),
    ]

    assert recall(results) == pytest.approx(2 / 3)
    assert mean_reciprocal_rank(results) == pytest.approx((1 + 1 / 2) / 3)


def test_the_threshold_separates_answerable_from_unanswerable_questions() -> None:
    results = [
        *(searched("answerable", best) for best in (0.62, 0.55, 0.51)),
        *(searched("unanswerable", best) for best in (0.30, 0.41, 0.47, 0.56)),
    ]

    threshold = best_threshold(results)

    assert threshold == pytest.approx((0.47 + 0.51) / 2)
    assert below(results, threshold) == pytest.approx(3 / 4)


@pytest.mark.llm
async def test_the_real_embedding_model_finds_the_lore_and_never_leaks() -> None:
    """Needs Ollama with the embedding model: uv run pytest -m llm"""
    model = PROFILES["high"].ollama_embedding_model
    client = LLMClient(LLMConfig(model=model))

    results = await search_all(read_lore_questions(), client.embed, model)

    assert not [result.question.id for result in results if result.leaked]
    assert recall(results) >= 0.8
    assert below(results, THRESHOLD) >= 0.75
