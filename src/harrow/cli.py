"""Command-line entry point (`uv run hs`)."""

import argparse
from collections.abc import Sequence
from pathlib import Path

from harrow import __version__
from harrow.llm import OLLAMA_URL, LLMConfig
from harrow.voice import VoiceConfig

STUDY_SCENE = Path("cases/01_greyhallow/scenes/study.yaml")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hs", description="Harrow & Sons: Claims of the Dead")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command")

    prototype = commands.add_parser(
        "prototype", help="technical prototype: a scene, voice input and one NPC"
    )
    prototype.add_argument("--model", default=LLMConfig().model, help="model name on the server")
    prototype.add_argument("--base-url", default=OLLAMA_URL, help="OpenAI-compatible server URL")
    prototype.add_argument("--lang", choices=["en", "de"], default="en", help="dialogue language")
    prototype.add_argument("--scene", type=Path, default=STUDY_SCENE, help="scene file")
    prototype.add_argument(
        "--speech-model", type=Path, default=VoiceConfig().model_file, help="whisper.cpp model"
    )
    prototype.add_argument(
        "--browser", action="store_true", help="open in the web browser instead of a game window"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "prototype":
        # Imported here: NiceGUI and whisper.cpp take a while to load.
        from harrow.prototype import PrototypeOptions, run_prototype

        run_prototype(
            PrototypeOptions(
                scene_file=args.scene,
                llm=LLMConfig(base_url=args.base_url, model=args.model),
                voice=VoiceConfig(model_file=args.speech_model),
                language=args.lang,
                browser=args.browser,
            )
        )
        return 0
    parser.print_help()
    return 0
