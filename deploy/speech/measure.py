"""Operator-only latency check inside the game container. No game session.

Use a synthetic recording of 我想爬上那棵老树。 Each call consumes a real turn.
Only timings and match flags leave this module, never tickets or captions.
"""
import http.client
import json
import secrets
import time

from websockets.sync.client import connect

from speech.audio import decode


def measure(wav, public=False):
    pcm = decode(wav)
    if len(pcm) > 160000:
        raise ValueError("Use a synthetic clip under five seconds")
    target = "wss://g.4mr.cn" if public else "ws://127.0.0.1:8080"
    clock = time.monotonic
    client = http.client.HTTPConnection("127.0.0.1", 4175, timeout=3)
    payload = {"subject": secrets.token_hex(32), "mode": "world", "actions": ["爬树", "北边小路"]}
    start = clock()
    try:
        client.request("POST", "/prepare", json.dumps(payload), {"Content-Type": "application/json"})
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError("Speech unavailable")
        token = json.loads(response.read(512))["token"]
    finally:
        client.close()

    # The device starts recording while the socket opens. A slow handshake
    # must count against release latency, too. Never wait for ready to start
    # the simulated microphone clock.
    recording = clock()
    release = recording + len(pcm) / 32000
    with connect(target + "/mud/speech/stream", proxy=None, compression=None,
                 open_timeout=4, close_timeout=1, max_size=4096) as ws:
        ws.send(json.dumps({"type": "start", "token": token}))
        if json.loads(ws.recv(timeout=3)) != {"type": "ready"}:
            raise RuntimeError("Stream unavailable")
        ready = clock()
        offset = 0
        first = None
        while True:
            if offset < len(pcm):
                stop = min(len(pcm), offset + 3200)
                wait = recording + stop / 32000 - clock()
                if wait <= 0:
                    ws.send(pcm[offset:stop])
                    offset = stop
                    if offset == len(pcm):
                        ws.send(json.dumps({"type": "end", "bytes": offset}))
                    continue
            else:
                wait = release + 25 - clock()
                if wait <= 0:
                    raise TimeoutError
            try:
                message = json.loads(ws.recv(timeout=wait))
            except TimeoutError:
                continue
            received = clock()
            if message["type"] == "partial":
                first = first or received
                continue
            if offset != len(pcm) or message["type"] != "final":
                raise RuntimeError("No valid final")
            return {
                "grant_ms": round((recording - start) * 1000),
                "ready_ms": round((ready - recording) * 1000),
                "first_ms": round((first - recording) * 1000) if first else None,
                "during": bool(first and first < release),
                "release_ms": round((received - release) * 1000),
                "exact": message["transcript"].rstrip("。") == "我想爬上那棵老树",
                "matched": message["command"] == "爬树",
            }
