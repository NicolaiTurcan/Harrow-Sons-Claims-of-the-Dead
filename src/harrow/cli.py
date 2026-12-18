"""Command-line entry point (`uv run hs`)."""

import argparse
import asyncio
import io
import logging
import random
import sqlite3
import sys
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from harrow import __version__
from harrow.agents.turn import TurnContext
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.problems import CaseError
from harrow.engine.cases.schema import Case
from harrow.engine.cases.texts import missing_translations, required_keys
from harrow.engine.fuzz import fuzz, unreached
from harrow.engine.playthroughs import check_playthroughs
from harrow.game import Games, SaveError
from harrow.i18n import set_language
from harrow.llama_server import LlamaServer, LlamaServerConfig, embedding_server_config
from harrow.llm import OLLAMA_URL, PROFILES, LLMClient, LLMConfig, LLMUnavailableError
from harrow.paths import CASES_DIR, MODELS_DIR, is_packaged
from harrow.play_text import play_text
from harrow.saves import SAVES_FILE, open_saves
from harrow.telemetry.events import Telemetry
from harrow.telemetry.report import export_jsonl, open_for_reading, summarize, summary_lines
from harrow.telemetry.store import TELEMETRY_FILE, SqliteSpanExporter, open_telemetry
from harrow.telemetry.tracing import instrumented, tracer_provider
from harrow.voice import VoiceConfig

if TYPE_CHECKING:  # Chroma and Pydantic AI load only with --llm
    from pydantic_ai.models import Model

    from harrow.agents.intent import LineReader
    from harrow.knowledge.retrieval import LoreSearch, Rewrite

MAIN_CASE = CASES_DIR / "01_greyhallow"
# The packaged game ships the lite model only; development uses the best one.
DEFAULT_PROFILE = "lite" if is_packaged() else "high"

log = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hs", description="Harrow & Sons: Claims of the Dead")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command")

    prototype = commands.add_parser(
        "prototype", help="technical prototype: a scene, voice input and one NPC"
    )
    add_model_arguments(prototype)
    prototype.add_argument("--model", help="model name on the server; default from --profile")
    add_server_arguments(prototype)
    prototype.add_argument("--lang", choices=["en", "de"], default="en", help="dialogue language")
    prototype.add_argument(
        "--case", type=Path, default=MAIN_CASE, help="case folder; its start scene is shown"
    )
    prototype.add_argument(
        "--speech-model", type=Path, default=VoiceConfig().model_file, help="whisper.cpp model"
    )
    prototype.add_argument(
        "--browser", action="store_true", help="open in the web browser instead of a game window"
    )

    validate = commands.add_parser(
        "validate-case", help="check a case folder and list every problem in it"
    )
    validate.add_argument("folder", type=Path, help="case folder, such as cases/01_greyhallow")
    validate.add_argument(
        "--fuzz",
        type=int,
        default=0,
        metavar="N",
        help="also play N random games, looking for crashes and content nobody reaches",
    )

    play = commands.add_parser(
        "play-text", help="developer console: play a case through the engine's actions"
    )
    play.add_argument("folder", type=Path, help="case folder, such as tests/cases/manor")
    play.add_argument("--seed", type=int, help="seed for every chance; random if left out")
    play.add_argument("--lang", choices=["en", "de"], default="en", help="language of case texts")
    play.add_argument(
        "--llm", action="store_true", help="NPCs answer your own words through the model"
    )
    play.add_argument(
        "--continue",
        dest="resume",
        action="store_true",
        help="go on with the game of this case played last",
    )
    play.add_argument(
        "--saves", type=Path, default=SAVES_FILE, help="the saves file; default in your data folder"
    )
    play.add_argument(
        "--telemetry",
        type=Path,
        default=TELEMETRY_FILE,
        help="the telemetry file, which never leaves this computer; default in your data folder",
    )
    play.add_argument(
        "--no-telemetry", action="store_true", help="record no spans and no events of this game"
    )
    add_model_arguments(play)
    add_server_arguments(play)
    play.add_argument(
        "--embedding-gguf",
        type=Path,
        help="embedding model file for the lore, used with --gguf; default from --profile",
    )

    gm = commands.add_parser(
        "gm",
        help="game master's console: an MCP server over the saved games, for development",
    )
    gm.add_argument(
        "--cases", type=Path, default=CASES_DIR, help="folder of case folders; default cases/"
    )
    gm.add_argument(
        "--saves", type=Path, default=SAVES_FILE, help="the saves file; default in your data folder"
    )
    gm.add_argument(
        "--telemetry",
        type=Path,
        default=TELEMETRY_FILE,
        help="where every call is recorded; default the game's telemetry file",
    )
    gm.add_argument("--no-telemetry", action="store_true", help="record no calls")
    telemetry = commands.add_parser(
        "telemetry",
        help="summary of the recorded games: latency, model requests, intents, lore, guards",
    )
    add_telemetry_file_argument(telemetry, TELEMETRY_FILE)
    telemetry.add_argument("--thread", help="only this playthrough, such as greyhallow-1")
    actions = telemetry.add_subparsers(dest="telemetry_action")
    export = actions.add_parser(
        "export", help="write sessions.jsonl, events.jsonl and spans.jsonl into a folder"
    )
    export.add_argument("folder", type=Path, help="where to write the files")
    # SUPPRESS keeps a --file given before `export` when none comes after it.
    add_telemetry_file_argument(export, argparse.SUPPRESS)
    return parser


def add_telemetry_file_argument(parser: argparse.ArgumentParser, default: object) -> None:
    parser.add_argument(
        "--file", type=Path, default=default, help="the telemetry file; default in your data folder"
    )


def add_model_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--profile",
        choices=list(PROFILES),
        default=DEFAULT_PROFILE,
        help="model profile: high (Qwen 3.5 9B) or lite (4B)",
    )
    parser.add_argument("--base-url", default=OLLAMA_URL, help="OpenAI-compatible server URL")


def add_server_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--gguf",
        type=Path,
        help="start the bundled llama-server with this model file instead of using --base-url; "
        "the packaged game always does, with the file of --profile",
    )
    parser.add_argument(
        "--llama-server",
        type=Path,
        default=LlamaServerConfig().executable,
        help="llama-server executable, used with --gguf",
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "prototype":
        # Imported here: NiceGUI and whisper.cpp take a while to load.
        from harrow.prototype import PrototypeOptions, run_prototype

        profile = PROFILES[args.profile]
        gguf = args.gguf
        if gguf is None and is_packaged():  # the packaged game has no Ollama
            gguf = MODELS_DIR / profile.gguf_file
        server = None
        if gguf is not None:
            server = LlamaServerConfig(executable=args.llama_server, model_file=gguf)
        try:
            run_prototype(
                PrototypeOptions(
                    case_folder=args.case,
                    llm=LLMConfig(base_url=args.base_url, model=args.model or profile.ollama_model),
                    voice=VoiceConfig(model_file=args.speech_model),
                    language=args.lang,
                    browser=args.browser,
                    server=server,
                )
            )
        except (CaseError, LLMUnavailableError) as exc:
            print(exc, file=sys.stderr)
            return 1
        return 0
    if args.command == "validate-case":
        return validate_case(args.folder, args.fuzz)
    if args.command == "play-text":
        return play_case(
            args.folder,
            args.seed,
            args.lang,
            play_models(args),
            resume=args.resume,
            saves=args.saves,
            telemetry=None if args.no_telemetry else args.telemetry,
        )
    if args.command == "gm":
        # Imported here: the console is for development, and the release build leaves it out.
        from harrow.mcp_server.server import run_console

        return run_console(args.cases, args.saves, None if args.no_telemetry else args.telemetry)
    if args.command == "telemetry":
        export = args.folder if args.telemetry_action == "export" else None
        return show_telemetry(args.file, args.thread, export=export)
    parser.print_help()
    return 0


def show_telemetry(file: Path, thread: str | None, *, export: Path | None = None) -> int:
    """Print the summary of the telemetry in `file`, or with `export` write it into that folder
    as JSON lines."""
    try:
        connection = open_for_reading(file)
    except FileNotFoundError:
        print(
            f"No telemetry in {file} yet: play a game with `hs play-text` first.", file=sys.stderr
        )
        return 1
    except sqlite3.Error as exc:
        print(f"{file} is not a telemetry file: {exc}", file=sys.stderr)
        return 1
    with closing(connection):
        if export is None:
            print("\n".join(summary_lines(summarize(connection, thread))))
            return 0
        written = export_jsonl(connection, export)
    lines = ", ".join(f"{table}.jsonl {count}" for table, count in written.items())
    print(f"{export}: {lines} lines")
    return 0


def validate_case(folder: Path, runs: int = 0) -> int:
    """Print every problem in the case, golden paths included, or how complete each
    translation is; then the report of `runs` random games."""
    try:
        case = load_case(folder)
    except CaseError as exc:
        print(exc, file=sys.stderr)
        return 1
    problems = check_playthroughs(case)
    if problems:
        print(CaseError(folder, problems), file=sys.stderr)
        return 1
    total = len(required_keys(case))
    endings = len(case.endings)
    print(f"{folder}: no problems; {total} English texts; golden paths reach all {endings} endings")
    for language, missing in missing_translations(case).items():
        print(f"{language}: {total - len(missing)} of {total} texts translated")
        for key in missing:
            print(f"  missing, shows in English: {key}")
    return fuzz_case(case, runs) if runs > 0 else 0


def fuzz_case(case: Case, runs: int) -> int:
    """Print what the random games found. A crash, a game that cannot end and evidence nobody
    collects are problems; other content nobody reached is only listed."""
    report = fuzz(case, runs)
    lengths = report.lengths
    print(
        f"fuzz: {runs} random games (seeds 0 to {runs - 1}), "
        f"{sum(lengths) // len(lengths)} actions on average, {max(lengths)} at most"
    )
    endings = ", ".join(f"{e.id} {report.endings[e.id]}" for e in case.endings)
    print(f"  endings: {endings}")
    missed = unreached(case, report.reached)
    for kind, ids in missed.items():
        if ids and kind != "evidence":
            print(f"  {kind} nobody reached: {', '.join(ids)}")
    problems = report.failures + [
        f"evidence nobody collected: {evidence}" for evidence in missed["evidence"]
    ]
    for problem in problems:
        print(f"  {problem}", file=sys.stderr)
    return 1 if problems else 0


type ModelSource = LLMConfig | LlamaServerConfig
"""A model on a running server, or a model file for the bundled llama-server to serve."""


@dataclass(frozen=True)
class ModelConfigs:
    """The model that voices the NPCs and the one that finds their lore."""

    chat: ModelSource
    embedding: ModelSource
    profile: str | None = None


def play_models(args: argparse.Namespace) -> ModelConfigs | None:
    """With --llm: the profile's models in Ollama, or with --gguf in two llama-servers."""
    if not args.llm:
        return None
    profile = PROFILES[args.profile]
    if args.gguf is None:
        return ModelConfigs(
            chat=LLMConfig(base_url=args.base_url, model=profile.ollama_model),
            embedding=LLMConfig(base_url=args.base_url, model=profile.ollama_embedding_model),
            profile=args.profile,
        )
    embedding_file = args.embedding_gguf or MODELS_DIR / profile.embedding_gguf_file
    return ModelConfigs(
        chat=LlamaServerConfig(executable=args.llama_server, model_file=args.gguf),
        embedding=embedding_server_config(args.llama_server, embedding_file),
        profile=args.profile,
    )


def play_case(
    folder: Path,
    seed: int | None,
    language: str,
    models: ModelConfigs | None = None,
    *,
    resume: bool = False,
    saves: Path | str = SAVES_FILE,
    telemetry: Path | str | None = None,
) -> int:
    """Play in the console, saved in `saves`; with `models`, the NPCs answer through them; with
    `telemetry`, the turns are recorded in that file."""
    try:
        case = load_case(folder)
    except CaseError as exc:
        print(exc, file=sys.stderr)
        return 1
    set_language(language)
    for stream in (sys.stdin, sys.stdout):  # piped on Windows they use the ANSI code page
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")
    seed = random.randrange(1_000_000) if seed is None else seed
    recording = None if telemetry is None else open_recording(telemetry, models)
    # One event loop for the whole game: the model client keeps its connections on it.
    servers: list[LlamaServer] = []
    with asyncio.Runner() as runner:
        try:
            context = TurnContext(case, language)
            if models is not None:
                try:
                    context = model_context(context, models, runner, servers, recording)
                except LLMUnavailableError as exc:
                    print(exc, file=sys.stderr)
                    return 1
            return runner.run(play_saved(context, saves, seed, resume=resume, telemetry=recording))
        finally:
            for server in servers:
                server.stop()
            if recording is not None:
                recording.close()


def open_recording(path: Path | str, models: ModelConfigs | None) -> Telemetry | None:
    """The telemetry of this game in `path`; None, with a warning, if the file cannot be
    opened: the game plays on without it."""
    try:
        store = open_telemetry(path)
    except (sqlite3.Error, OSError) as exc:
        log.warning("Telemetry is not recorded: %s", exc)
        return None
    provider = tracer_provider(SqliteSpanExporter(store))
    if models is None:
        return Telemetry(store, provider)
    return Telemetry(
        store,
        provider,
        profile=models.profile,
        chat_model=model_name(models.chat),
        embedding_model=model_name(models.embedding),
    )


def model_name(source: ModelSource) -> str:
    return source.model if isinstance(source, LLMConfig) else source.model_file.name


async def play_saved(
    context: TurnContext,
    saves: Path | str,
    seed: int,
    *,
    resume: bool,
    telemetry: Telemetry | None = None,
) -> int:
    async with open_saves(saves) as opened:
        games = Games(context, opened, telemetry)
        try:
            await play_text(games, sys.stdin, sys.stdout, seed, resume=resume)
        except SaveError as exc:
            print(exc, file=sys.stderr)
            return 1
    return 0


def model_context(
    context: TurnContext,
    models: ModelConfigs,
    runner: asyncio.Runner,
    servers: list[LlamaServer],
    telemetry: Telemetry | None = None,
) -> TurnContext:
    """The NPCs' voice, their memory, and when the embedding model is there their lore and
    Graves's free lines; `LLMUnavailableError` if the chat model cannot answer. Servers started
    go to `servers`; with `telemetry`, every request to the chat model gets a span."""
    # Pydantic AI and Chroma take seconds to load, so only with --llm.
    from harrow.agents.npc_voice import NpcVoice
    from harrow.agents.summary import Summarizer
    from harrow.knowledge.rewrite import QueryRewriter

    client = LLMClient(runner.run(connect(models.chat, servers)))
    runner.run(client.ensure_ready())
    chat = client.chat_model()
    if telemetry is not None:
        chat = instrumented(chat, telemetry.provider)
    embedder = runner.run(embedding_client(models.embedding, servers))
    lore = runner.run(lore_search(context.case, embedder, QueryRewriter(chat)))
    reader = runner.run(line_reader(context.case, embedder, chat))
    return replace(
        context,
        speak=NpcVoice(chat).reply,
        lore=lore,
        summarize=Summarizer(chat),
        understand=reader,
    )


async def connect(source: ModelSource, servers: list[LlamaServer]) -> LLMConfig:
    """Where to reach the model, starting llama-server for a model file."""
    if isinstance(source, LLMConfig):
        return source
    server = LlamaServer(source)
    servers.append(server)
    server.start()
    await server.wait_until_ready()
    return server.llm_config()


async def embedding_client(source: ModelSource, servers: list[LlamaServer]) -> LLMClient | None:
    """The embedding model, or None, with a warning, when it cannot start."""
    try:
        return LLMClient(await connect(source, servers))
    except LLMUnavailableError as exc:
        log.warning("The NPCs talk without lore, and free lines are not understood: %s", exc)
        return None


async def lore_search(
    case: Case, embedder: LLMClient | None, rewrite: Rewrite | None
) -> LoreSearch | None:
    """The lore search, or None without the embedding model."""
    from harrow.knowledge.retrieval import open_lore_search

    return None if embedder is None else await open_lore_search(case, embedder, rewrite)


async def line_reader(case: Case, embedder: LLMClient | None, chat: Model) -> LineReader | None:
    """What reads Graves's free lines, or None, with a warning, when it cannot: without the
    embedding model, or with a classifier trained on another one."""
    from harrow.agents.intent import IntentModelError, open_line_reader

    if embedder is None:
        return None
    try:
        return await open_line_reader(case, embedder, chat)
    except (IntentModelError, LLMUnavailableError) as exc:
        log.warning("Free lines are not understood: %s", exc)
        return None
