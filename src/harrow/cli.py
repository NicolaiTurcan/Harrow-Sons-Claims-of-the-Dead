"""Command-line entry point (`uv run hs`)."""

import argparse
import asyncio
import io
import random
import sys
from collections.abc import Sequence
from pathlib import Path

from harrow import __version__
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.problems import CaseError
from harrow.engine.cases.schema import Case
from harrow.engine.cases.texts import missing_translations, required_keys
from harrow.engine.fuzz import fuzz, unreached
from harrow.engine.playthroughs import check_playthroughs
from harrow.i18n import set_language
from harrow.llama_server import LlamaServerConfig
from harrow.llm import OLLAMA_URL, PROFILES, LLMClient, LLMConfig, LLMUnavailableError
from harrow.paths import CASES_DIR, MODELS_DIR, is_packaged
from harrow.play_text import Speaker, play_text
from harrow.voice import VoiceConfig

MAIN_CASE = CASES_DIR / "01_greyhallow"
# The packaged game ships the lite model only; development uses the best one.
DEFAULT_PROFILE = "lite" if is_packaged() else "high"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hs", description="Harrow & Sons: Claims of the Dead")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command")

    prototype = commands.add_parser(
        "prototype", help="technical prototype: a scene, voice input and one NPC"
    )
    add_model_arguments(prototype)
    prototype.add_argument("--model", help="model name on the server; default from --profile")
    prototype.add_argument(
        "--gguf",
        type=Path,
        help="start the bundled llama-server with this model file instead of using --base-url; "
        "the packaged game always does, with the file of --profile",
    )
    prototype.add_argument(
        "--llama-server",
        type=Path,
        default=LlamaServerConfig().executable,
        help="llama-server executable, used with --gguf",
    )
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
    add_model_arguments(play)
    return parser


def add_model_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--profile",
        choices=list(PROFILES),
        default=DEFAULT_PROFILE,
        help="model profile: high (Qwen 3.5 9B) or lite (4B)",
    )
    parser.add_argument("--base-url", default=OLLAMA_URL, help="OpenAI-compatible server URL")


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
        llm = None
        if args.llm:
            llm = LLMConfig(base_url=args.base_url, model=PROFILES[args.profile].ollama_model)
        return play_case(args.folder, args.seed, args.lang, llm)
    parser.print_help()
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


def play_case(folder: Path, seed: int | None, language: str, llm: LLMConfig | None = None) -> int:
    """Play in the console; with `llm`, the NPCs answer through that model."""
    try:
        case = load_case(folder)
    except CaseError as exc:
        print(exc, file=sys.stderr)
        return 1
    set_language(language)
    if isinstance(sys.stdout, io.TextIOWrapper):  # piped on Windows it would be the ANSI code page
        sys.stdout.reconfigure(encoding="utf-8")
    seed = random.randrange(1_000_000) if seed is None else seed
    # One event loop for the whole game: the model client keeps its connections on it.
    with asyncio.Runner() as runner:
        speak = None
        if llm is not None:
            try:
                speak = model_speaker(llm, runner)
            except LLMUnavailableError as exc:
                print(exc, file=sys.stderr)
                return 1
        play_text(case, seed, sys.stdin, sys.stdout, speak=speak, language=language)
    return 0


def model_speaker(llm: LLMConfig, runner: asyncio.Runner) -> Speaker:
    """NPC replies through the model; `LLMUnavailableError` if it cannot answer."""
    from harrow.agents.npc_voice import NpcVoice  # loads Pydantic AI, so only with --llm

    client = LLMClient(llm)
    runner.run(client.ensure_ready())
    voice = NpcVoice(client.chat_model())
    return lambda turn: runner.run(voice.reply(turn))
