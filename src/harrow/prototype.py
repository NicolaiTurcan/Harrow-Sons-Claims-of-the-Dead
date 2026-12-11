"""Stage-1 technical prototype: a scene with hotspots, voice input and a streamed NPC reply.

Run it with `uv run hs prototype`. It proves the pieces work together on the player's machine;
the real game screen comes in stage 4.
"""

import asyncio
import atexit
import struct
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from nicegui import app, ui
from nicegui.events import GenericEventArguments, KeyEventArguments
from openai.types.chat import ChatCompletionMessageParam

from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Scene
from harrow.i18n import set_language, t, use_case
from harrow.llama_server import LlamaServer, LlamaServerConfig
from harrow.llm import LLMClient, LLMConfig, LLMUnavailableError
from harrow.voice import Recorder, Transcriber, VoiceConfig, VoiceUnavailableError

LANGUAGES = {"en": "English", "de": "German"}

WEBVIEW2_MISSING = (
    "The game window needs Microsoft Edge WebView2, which is not installed. "
    "Opening the prototype in your web browser instead. Get WebView2 (free) from "
    "https://developer.microsoft.com/microsoft-edge/webview2/ (Evergreen Standalone Installer)."
)

NPC_NAME = "Molly Pascoe, housemaid"
NPC_CALLED = "Molly"
NPC_PROMPT = """\
You are Molly Pascoe, nineteen, housemaid at Wrenfield House on the island of Greyhallow,
Cornwall, on the morning of 15 November 1891. You are speaking to an insurance investigator
from Harrow & Sons of London, in the study where your master, Sir Edmund Vael, lies dead in his
chair.

What you know:
- At half past seven this morning Sir Edmund did not answer at the study door. It was locked
  from the inside. Mr Croft and Master Thomas broke it down and found him dead.
- Last night at about nine you heard Sir Edmund and Mr Croft quarrelling in the study. You
  caught the word "reports" and Sir Edmund shouting "I'll see you hang first".
- You know nothing else about the death. If asked, say you don't know; never invent facts.

How you answer:
- Answer only what the investigator asked, in one short sentence, two at most. Never add facts
  he did not ask about: he has to draw them out of you with more questions.
- Asked who you are, say your name and that you are the housemaid, nothing more.
- Never mention dates, years or the time of day unless he asks when something happened.
- You are a nervous young Cornish servant: plain words, polite, you call him "sir".
- Answer in {language}. Speak only your own words: no stage directions, nothing in asterisks.
"""

HOTSPOT_CSS = """
.hotspot {
  fill: transparent;
  stroke: transparent;
  pointer-events: all;
  cursor: pointer;
  vector-effect: non-scaling-stroke;
  transition: fill 0.2s, stroke 0.2s;
}
.hotspot:hover {
  fill: rgba(255, 214, 140, 0.18);
  stroke: rgba(255, 214, 140, 0.9);
  stroke-width: 2px;
}
"""


@dataclass(frozen=True)
class PrototypeOptions:
    case_folder: Path
    llm: LLMConfig
    voice: VoiceConfig
    language: str
    browser: bool
    server: LlamaServerConfig | None = None  # None: use the server at `llm.base_url` (Ollama)


def png_size(path: Path) -> tuple[int, int]:
    """Width and height of a PNG, read from its header."""
    with path.open("rb") as file:
        header = file.read(24)
    width, height = struct.unpack(">II", header[16:24])
    return width, height


def hotspots_svg(scene: Scene) -> str:
    """SVG layer with one polygon per hotspot, drawn over the picture.

    The nested `viewBox="0 0 1 1"` stretches over the whole picture, so polygon points stay in
    the same 0..1 fractions as in the scene file.
    """
    polygons = "".join(
        f'<polygon id="hotspot-{h.id}" class="hotspot" '
        f'points="{" ".join(f"{x},{y}" for x, y in h.polygon)}" />'
        for h in scene.hotspots
    )
    return (
        '<svg x="0" y="0" width="100%" height="100%" viewBox="0 0 1 1" '
        f'preserveAspectRatio="none">{polygons}</svg>'
    )


def npc_messages(language: str) -> list[ChatCompletionMessageParam]:
    return [{"role": "system", "content": NPC_PROMPT.format(language=LANGUAGES[language])}]


def webview2_installed() -> bool:
    """Whether Windows has the Edge WebView2 runtime that the game window needs.

    Without it pywebview silently falls back to Internet Explorer, which cannot run the UI.
    Windows 11 ships the runtime; many Windows 10 machines lack it.
    """
    if sys.platform != "win32":
        return True
    import winreg  # Windows-only module

    client = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    places = [
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\{client}"),
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\{client}"),
        (winreg.HKEY_CURRENT_USER, rf"Software\{client}"),
    ]
    for hive, key in places:
        try:
            with winreg.OpenKey(hive, key) as opened:
                version = str(winreg.QueryValueEx(opened, "pv")[0])
                try:
                    location = str(winreg.QueryValueEx(opened, "location")[0])
                except OSError:
                    location = None
        except OSError:
            continue
        if webview2_present(version, location):
            return True
    return False


def webview2_present(version: str, location: str | None) -> bool:
    """Whether a WebView2 registry entry points at a runtime that is really there.

    An uninstall leaves version 0.0.0.0 behind, and a fresh Windows Sandbox has the entry
    without the files, so the program file itself is checked when the entry says where it is.
    """
    if not any(part.strip("0") for part in version.split(".")):
        return False
    if location is None:
        return True
    return (Path(location) / version / "msedgewebview2.exe").is_file()


def run_prototype(options: PrototypeOptions) -> None:
    """Open the prototype window; raises `LLMUnavailableError` if llama-server cannot start."""
    case = load_case(options.case_folder)
    use_case(case)
    set_language(options.language)
    scene_id = case.manifest.start_scene
    scene = case.scenes[scene_id]
    server = None
    llm_config = options.llm
    if options.server is not None:
        server = LlamaServer(options.server)
        server.start()
        atexit.register(server.stop)
        llm_config = server.llm_config()
    llm = LLMClient(llm_config)
    transcriber = Transcriber(options.voice)
    native = not options.browser
    if native and not webview2_installed():
        print(WEBVIEW2_MISSING, file=sys.stderr)
        native = False

    def root() -> None:
        build_page(scene_id, scene, llm, server, transcriber, options)

    if native and sys.platform == "win32":
        app.native.start_args["gui"] = "edgechromium"  # never fall back to Internet Explorer
    ui.run(
        root,
        host="127.0.0.1",  # NiceGUI's browser mode would otherwise listen on the whole network
        title=t("ui.prototype.window_title"),
        dark=True,
        native=native,
        fullscreen=native,
        reload=False,
        show_welcome_message=False,
    )


def build_page(
    scene_id: str,
    scene: Scene,
    llm: LLMClient,
    server: LlamaServer | None,
    transcriber: Transcriber,
    options: PrototypeOptions,
) -> None:
    history = npc_messages(options.language)
    recorder = Recorder()
    ui.add_css(HOTSPOT_CSS)
    ui.query(".nicegui-content").classes("p-0")

    with ui.row().classes("w-full h-screen no-wrap gap-0 bg-black"):
        with ui.element("div").classes("grow h-full flex items-center justify-center"):
            picture = ui.interactive_image(scene.image, content=hotspots_svg(scene))
            width, height = png_size(scene.image)
            picture.style(f"width: min(100%, calc(100vh * {width} / {height}))")

        with ui.column().classes("w-[26rem] h-full p-4 gap-3 bg-stone-900 no-wrap"):
            ui.label(t(f"case.scenes.{scene_id}.title")).classes("text-xl text-amber-200")
            with ui.card().classes("w-full bg-stone-800"):
                object_name = ui.label(t("ui.prototype.look_around"))
                object_name.classes("text-amber-100 font-bold")
                object_text = ui.label(t("ui.prototype.look_hint")).classes("text-stone-300")
            ui.separator()
            ui.label(t("ui.prototype.talking_to", name=NPC_NAME)).classes("text-stone-400")
            with ui.scroll_area().classes("w-full grow bg-stone-950 rounded") as chat_area:
                chat = ui.column().classes("w-full gap-2")
            status = ui.label("").classes("text-xs text-stone-400")
            with ui.row().classes("w-full no-wrap items-center"):
                field = ui.input(placeholder=t("ui.prototype.ask", name=NPC_CALLED))
                field.classes("grow")
                mic = ui.button(icon="mic").props("round flat")
                mic.tooltip(t("ui.prototype.hold_to_speak"))
                send_button = ui.button(icon="send").props("round flat")
    for control in (field, send_button, mic):
        control.disable()  # `prepare` enables them once the models can answer

    def show_hotspot(event: GenericEventArguments) -> None:
        element_id = str(event.args.get("element_id", ""))
        hotspot = scene.hotspot(element_id.removeprefix("hotspot-"))
        if hotspot is not None:
            key = f"case.scenes.{scene_id}.hotspots.{hotspot.id}"
            object_name.set_text(t(f"{key}.name"))
            object_text.set_text(t(f"{key}.description"))

    def add_line(speaker: str, text: str, color: str) -> ui.label:
        with chat:
            ui.label(speaker).classes("text-xs text-stone-500 -mb-2")
            line = ui.label(text).classes(f"{color} whitespace-pre-wrap")
        chat_area.scroll_to(percent=1)
        return line

    answering = False

    async def send() -> None:
        nonlocal answering
        question = str(field.value).strip()
        if not question or answering:
            return
        answering = True
        field.set_value("")
        send_button.props("loading")
        add_line(t("ui.prototype.you"), question, "text-stone-200")
        reply = add_line("Molly", "…", "text-amber-100")
        history.append({"role": "user", "content": question})
        started = time.perf_counter()
        first_words: float | None = None
        pieces: list[str] = []
        try:
            async for piece in llm.stream_reply(history):
                first_words = first_words or time.perf_counter() - started
                pieces.append(piece)
                reply.set_text("".join(pieces))
                chat_area.scroll_to(percent=1)
        except LLMUnavailableError as exc:
            history.pop()
            reply.set_text(str(exc))
            reply.classes(replace="text-red-400 whitespace-pre-wrap")
            return
        finally:
            answering = False
            send_button.props(remove="loading")
        history.append({"role": "assistant", "content": "".join(pieces)})
        total = time.perf_counter() - started
        status.set_text(
            t(
                "ui.prototype.timing",
                first=f"{first_words or total:.2f}",
                total=f"{total:.2f}",
                model=llm.config.model,
                language=LANGUAGES[options.language],
            )
        )

    def start_listening() -> None:
        try:
            recorder.start()
        except VoiceUnavailableError as exc:
            ui.notify(str(exc), type="negative")
            return
        mic.props("color=red")
        status.set_text(t("ui.prototype.listening"))

    async def stop_listening() -> None:
        if not recorder.recording:
            return
        audio = recorder.stop()
        mic.props(remove="color=red")
        status.set_text(t("ui.prototype.recognising"))
        started = time.perf_counter()
        try:
            text = await asyncio.to_thread(transcriber.transcribe, audio, options.language)
        except VoiceUnavailableError as exc:
            ui.notify(str(exc), type="negative", multi_line=True)
            status.set_text("")
            return
        field.set_value(f"{field.value} {text}".strip())
        status.set_text(
            t("ui.prototype.recognised", seconds=f"{time.perf_counter() - started:.2f}")
        )

    def toggle_fullscreen(event: KeyEventArguments) -> None:
        if event.key == "F11" and event.action.keydown and app.native.main_window:
            app.native.main_window.toggle_fullscreen()

    async def prepare() -> None:
        try:
            if server is not None:
                status.set_text(t("ui.prototype.starting_server"))
                await server.wait_until_ready()
            status.set_text(t("ui.prototype.loading_model", model=llm.config.model))
            await llm.ensure_ready()
            await llm.warm_up(history)
        except LLMUnavailableError as exc:
            status.set_text(str(exc))
            status.classes(replace="text-xs text-red-400")
            return
        field.enable()
        send_button.enable()
        status.set_text(t("ui.prototype.loading_speech"))
        try:
            await asyncio.to_thread(transcriber.load)
        except VoiceUnavailableError as exc:
            status.set_text(str(exc))
            status.classes(replace="text-xs text-red-400")
            return
        mic.enable()
        status.set_text(t("ui.prototype.ready"))

    picture.on("svg:pointerup", show_hotspot)
    field.on("keydown.enter", send)
    send_button.on_click(send)
    mic.on("pointerdown", start_listening)
    mic.on("pointerup", stop_listening)
    mic.on("pointerleave", stop_listening)
    ui.keyboard(on_key=toggle_fullscreen)
    ui.timer(0.1, prepare, once=True)
