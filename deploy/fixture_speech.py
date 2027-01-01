"""Offline provider mounted only in the disposable CI game container."""

from io import BytesIO
import wave


def ready():
    return True


def transcribe(wav: bytes, cancelled) -> str:
    if cancelled():
        raise RuntimeError("cancelled")
    with wave.open(BytesIO(wav), "rb") as clip:
        if (clip.getnchannels(), clip.getsampwidth(), clip.getframerate()) != (1, 2, 16000):
            raise ValueError("unexpected test format")
        if clip.getnframes() != 16000 or len(clip.readframes(16000)) != 32000:
            raise ValueError("incomplete test audio")
    return "爬树"


def transcribe_stream(read, cancelled, partial) -> str:
    # The client waits for this caption before sending the remaining 900 ms.
    cycle = b"\xe8\x03" * 40 + b"\x18\xfc" * 40
    if read(4) != cycle * 20 or cancelled():
        raise ValueError("missing initial PCM")
    partial("我想爬上")
    if read(4) != cycle * 180 or read(4) != b"" or cancelled():
        raise ValueError("incomplete PCM or missing end")
    return "我想爬上那棵老树。"


def configured(env):
    return True  # Local substitute never opens a provider connection.
