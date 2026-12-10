"""Turn the player's speech into text, fully offline.

Speech is recorded from the microphone with `sounddevice` and transcribed by whisper.cpp
through `pywhispercpp`. Neither pulls in FFmpeg: the audio never touches a file.
"""

import math
import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt
from pydantic import BaseModel, ConfigDict

from harrow.paths import MODELS_DIR

type Audio = npt.NDArray[np.float32]

SAMPLE_RATE = 16_000  # whisper.cpp expects 16 kHz mono float32 samples
MIN_SPEECH_SECONDS = 0.3  # shorter presses are accidental clicks; whisper invents text for them
WINDOW_SECONDS = 30  # whisper always encodes a 30 s window ...
CONTEXT_PER_SECOND = 50  # ... as 1500 audio-context frames
CONTEXT_MARGIN = 64  # frames on top of the speech itself, or the last word gets cut
WHISPER_MODEL_URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main"


class VoiceConfig(BaseModel):
    """Which whisper.cpp model file to use."""

    model_config = ConfigDict(frozen=True)

    model_file: Path = MODELS_DIR / "ggml-small-q8_0.bin"


class VoiceUnavailableError(Exception):
    """No microphone, no audio library or no speech model."""


class SpeechModel(Protocol):
    # `Any`: pywhispercpp's own signature takes untyped `**params` and returns its Segment list.
    def transcribe(self, media: Audio, **params: Any) -> list[Any]: ...


def load_whisper(config: VoiceConfig) -> SpeechModel:
    if not config.model_file.is_file():
        name = config.model_file.name
        raise VoiceUnavailableError(
            f"Speech model not found: {config.model_file}. "
            f"Download it from {WHISPER_MODEL_URL}/{name} into {config.model_file.parent}/."
        )
    # Imported here: loading the whisper.cpp library slows down every `hs` command otherwise.
    from pywhispercpp.model import Model

    return Model(
        str(config.model_file),
        redirect_whispercpp_logs_to=None,  # whisper.cpp prints its loading log to stderr
        print_progress=False,
        print_realtime=False,
        n_threads=min(8, max(1, (os.cpu_count() or 2) // 2)),
    )


def audio_context(audio: Audio) -> int:
    """How much of whisper's 30 s window to encode for this recording; 0 means all of it.

    A question takes a few seconds. Encoding only that part instead of the padded 30 s makes
    recognition several times faster (2.7 s -> 0.45 s on 4 cores) with the same text.
    """
    seconds = len(audio) / SAMPLE_RATE
    frames = math.ceil(seconds * CONTEXT_PER_SECOND) + CONTEXT_MARGIN
    return 0 if frames >= WINDOW_SECONDS * CONTEXT_PER_SECOND else frames


class Transcriber:
    """Loads the speech model once and turns recorded audio into text."""

    def __init__(
        self,
        config: VoiceConfig,
        load_model: Callable[[VoiceConfig], SpeechModel] = load_whisper,
    ) -> None:
        self.config = config
        self._load_model = load_model
        self._model: SpeechModel | None = None
        self._lock = threading.Lock()  # one whisper.cpp context must not run twice at once

    def load(self) -> None:
        """Load the model now instead of on the first transcription. Slow: call off the UI loop."""
        with self._lock:
            self._loaded_model()

    def transcribe(self, audio: Audio, language: str) -> str:
        if len(audio) < SAMPLE_RATE * MIN_SPEECH_SECONDS:
            return ""
        with self._lock:
            segments = self._loaded_model().transcribe(
                audio, language=language, audio_ctx=audio_context(audio)
            )
        return " ".join(str(segment.text).strip() for segment in segments).strip()

    def _loaded_model(self) -> SpeechModel:
        """Callers hold `self._lock`."""
        if self._model is None:
            self._model = self._load_model(self.config)
        return self._model


class Recorder:
    """Records the microphone between `start()` and `stop()`."""

    def __init__(self) -> None:
        self._chunks: list[Audio] = []
        self._stream: Any = None  # sounddevice.InputStream; sounddevice ships no type hints

    @property
    def recording(self) -> bool:
        return self._stream is not None

    def start(self) -> None:
        try:
            # Imported here: on Linux, importing sounddevice fails when PortAudio is missing,
            # and that must not stop the rest of the game from loading.
            import sounddevice

            self._chunks = []
            self._stream = sounddevice.InputStream(
                samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=self._collect
            )
            self._stream.start()
        except OSError as exc:  # sounddevice.PortAudioError is an OSError too
            self._stream = None
            raise VoiceUnavailableError(f"The microphone could not be opened: {exc}") from exc

    def stop(self) -> Audio:
        if self._stream is None:
            return np.zeros(0, dtype=np.float32)
        self._stream.stop()
        self._stream.close()
        self._stream = None
        if not self._chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(self._chunks)[:, 0]

    def _collect(self, indata: Audio, *_: object) -> None:
        self._chunks.append(indata.copy())
