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
