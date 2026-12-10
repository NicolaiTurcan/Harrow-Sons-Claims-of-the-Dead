from pathlib import Path
from typing import Any

import numpy as np
import pytest

from harrow.voice import (
    SAMPLE_RATE,
    Audio,
    Transcriber,
    VoiceConfig,
    VoiceUnavailableError,
    load_whisper,
)


class Segment:
    def __init__(self, text: str) -> None:
        self.text = text


class FakeWhisper:
    def __init__(self, *texts: str) -> None:
        self.texts = texts
        self.calls: list[dict[str, Any]] = []

    def transcribe(self, media: Audio, **params: Any) -> list[Any]:
        self.calls.append({"samples": len(media), **params})
        return [Segment(text) for text in self.texts]


def seconds_of_audio(seconds: float) -> Audio:
    return np.zeros(int(SAMPLE_RATE * seconds), dtype=np.float32)


def test_transcribe_joins_segments_in_the_requested_language() -> None:
    whisper = FakeWhisper(" Where were you", " last night?")
    transcriber = Transcriber(VoiceConfig(), load_model=lambda _: whisper)

    assert transcriber.transcribe(seconds_of_audio(2), "de") == "Where were you last night?"
    assert whisper.calls[0]["language"] == "de"


@pytest.mark.parametrize(
    ("seconds", "encodes_whole_window"),
    [(3, False), (29.9, True), (45, True)],
)
def test_short_questions_skip_the_padded_part_of_the_window(
    seconds: float, encodes_whole_window: bool
) -> None:
    whisper = FakeWhisper("Yes, sir.")
    Transcriber(VoiceConfig(), load_model=lambda _: whisper).transcribe(
        seconds_of_audio(seconds), "en"
    )

    assert (whisper.calls[0]["audio_ctx"] == 0) is encodes_whole_window


def test_a_click_on_the_mic_is_not_transcribed() -> None:
    loads: list[VoiceConfig] = []

    def load(config: VoiceConfig) -> FakeWhisper:
        loads.append(config)
        return FakeWhisper("Thank you.")  # what whisper invents for silence

    transcriber = Transcriber(VoiceConfig(), load_model=load)

    assert transcriber.transcribe(seconds_of_audio(0.1), "en") == ""
    assert loads == []


def test_the_model_is_loaded_once() -> None:
    loads: list[VoiceConfig] = []

    def load(config: VoiceConfig) -> FakeWhisper:
        loads.append(config)
        return FakeWhisper("Yes, sir.")

    transcriber = Transcriber(VoiceConfig(), load_model=load)
    transcriber.load()
    transcriber.transcribe(seconds_of_audio(1), "en")
    transcriber.transcribe(seconds_of_audio(1), "en")

    assert len(loads) == 1


def test_missing_speech_model_says_where_to_get_it(tmp_path: Path) -> None:
    config = VoiceConfig(model_file=tmp_path / "ggml-small-q8_0.bin")

    with pytest.raises(VoiceUnavailableError, match=r"ggml-small-q8_0\.bin into"):
        load_whisper(config)
