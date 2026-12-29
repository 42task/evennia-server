"""Convert the two Rokid recording paths to mono 16 kHz signed PCM."""
import math
import struct
from array import array

MAX_BYTES = 2 * 1024 * 1024


def decode(wav):
    # The deployment image pins Python 3.12 (audioop is removed in 3.13).
    import audioop

    def require(ok):
        if not ok:
            raise ValueError("invalid WAV")

    require(44 <= len(wav) <= MAX_BYTES and wav[:4] == b"RIFF" and wav[8:12] == b"WAVE")
    require(struct.unpack_from("<I", wav, 4)[0] + 8 == len(wav))
    offset = 12
    rate = samples = None
    while offset < len(wav):
        require(offset + 8 <= len(wav))
        tag, size = struct.unpack_from("<4sI", wav, offset)
        offset += 8
        require(offset + size <= len(wav))
        if tag == b"fmt ":
            require(rate is None and size >= 16)
            fmt, channels, rate, speed, align, bits = struct.unpack_from("<HHIIHH", wav, offset)
            require((fmt == 1 and bits in (16, 24, 32)) or (fmt == 3 and bits == 32))
            require(channels in (1, 2) and 8000 <= rate <= 48000)
            require(align == channels * (bits // 8) and speed == rate * align)
        elif tag == b"data":
            require(rate is not None and samples is None)
            require(size % align == 0 and speed * .08 <= size <= speed * 20.25)
            samples = wav[offset:offset + size]
        offset += size + size % 2
    require(offset == len(wav) and samples)
    if fmt == 3:
        pcm = array("h")
        for (value,) in struct.iter_unpack("<f", samples):
            require(math.isfinite(value))
            pcm.append(int(max(-1, min(1, value)) * 32767))
        samples = pcm.tobytes()
    elif bits != 16:
        samples = audioop.lin2lin(samples, bits // 8, 2)
    if channels == 2:
        samples = audioop.tomono(samples, 2, .5, .5)
    if rate != 16000:
        samples, _ = audioop.ratecv(samples, 2, 1, rate, 16000, None)
    return samples
