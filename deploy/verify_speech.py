"""Verify the public speech routes on the disposable ci-smoke.sh stack only.

    python deploy/verify_speech.py "$origin" --disposable-game "$game"

Mount deploy/fixture_speech.py read-only over the image's speech/provider.py
and set STORM_SPEECH=1. This script never needs a real recording or API key.
"""

import argparse
from contextlib import ExitStack
import http.client
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import wave

from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

from verify_glasses import Player, gather_glasses, local_port, post


PROVIDER = "/opt/evennia/deploy/speech/provider.py"
TURN = "/mud/speech/turn"


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def check_stack(game, port):
    """Require the actual offline fixture before sending anything to the stack."""
    check(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", game), "容器名无效")

    def docker(*args):
        return subprocess.check_output(["docker", *args], timeout=10, text=True).strip()

    def inspect(template):
        return docker("container", "inspect", "--format", template, game)

    check(inspect('{{index .Config.Labels "stormcliff.multiplayer-test"}}') == "true", "仅限隔离测试容器")
    bindings = json.loads(inspect('{{json (index .NetworkSettings.Ports "8080/tcp")}}'))
    check(bindings == [{"HostIp": "127.0.0.1", "HostPort": str(port)}], "地址不是测试容器的回环端口")
    mounts = json.loads(inspect("{{json .Mounts}}"))
    check(any(m["Destination"] == PROVIDER and m["Type"] == "bind" and not m["RW"] for m in mounts),
          "需要只读挂载语音替身")
    fixture = Path(__file__).with_name("fixture_speech.py").read_text(encoding="utf-8")
    check(docker("exec", game, "cat", PROVIDER) == fixture.strip(), "语音服务未使用测试替身")
    configured = docker("exec", game, "python", "-IS", "-c",
                        "import os; print(os.getenv('STORM_SPEECH') == '1' and not os.getenv('MINIMAX_API_KEY'))")
    check(configured == "True", "请仅启用隔离语音服务，勿配置模型密钥")


def test_clip():
    # One second of synthetic PCM, larger than the unchanged 4 KiB game limit.
    buf = BytesIO()
    with wave.open(buf, "wb") as clip:
        clip.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        clip.writeframes((b"\xe8\x03" * 40 + b"\x18\xfc" * 40) * 200)
    return buf.getvalue()


def request(port, path, body, statuses, headers=None):
    # No proxies, redirects or retries. Do not print headers, tickets or bodies.
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        client.request("POST", path, body, headers or {"Content-Type": "application/json"})
        response = client.getresponse()
        check(response.status in statuses, f"{path} 预期 {statuses}，实际 HTTP {response.status}")
        if response.status == 200:
            check("no-store" in response.getheader("Cache-Control", ""), "语音结果不应缓存")
            return json.loads(response.read(4096))
    finally:
        client.close()


def verify_stream(port, audio, spent, fresh):
    url = f"ws://127.0.0.1:{port}/mud/speech/stream"
    with wave.open(BytesIO(audio), "rb") as clip:
        pcm = clip.readframes(clip.getnframes())

    def expect(ws, data, message):
        check(json.loads(ws.recv(timeout=5)) == data, message)

    for token in (spent, fresh):
        with connect(url, origin="null", proxy=None, compression=None, open_timeout=5,
                     close_timeout=1, max_size=4096) as ws:
            ws.send(json.dumps({"type": "start", "token": token}))
            if token == spent:
                expect(ws, {"type": "error", "status": 401}, "上传过 WAV 的票据不可用于流式识别")
                continue
            expect(ws, {"type": "ready"}, "流式录音未就绪")
            ws.send(pcm[:3200])
            expect(ws, {"type": "partial", "transcript": "我想爬上"}, "松手前未收到临时字幕")
            ws.send(pcm[3200:])
            ws.send(json.dumps({"type": "end", "bytes": len(pcm)}))
            expect(ws, {"type": "final", "transcript": "我想爬上那棵老树。", "command": "爬树"},
                   "流式最终转写或行动建议有误")


def verify(port):
    for path in ("/prepare", "/mud/speech/prepare", "/mud/mini/prepare"):
        request(port, path, b"{}", (404,))
    request(port, "/mud/speech/agent/completions", b"{}", (401,),
            {"Authorization": "Bearer " + "0" * 48})
    audio = test_clip()

    def turn(ticket, expected):
        return request(port, TURN, audio, expected, {
            "Content-Type": "application/octet-stream",
            "X-Coast-Format": "audio/wav",
            "X-Coast-Client": "glasses-v1",
            "Authorization": "Bearer " + ticket,
        })

    with ExitStack() as stack:
        # Device 14 is outside verify_glasses' group and the mini player's identity.
        eye = Player(port, 14)
        stack.callback(eye.close)
        gather_glasses(eye)
        check("爬树" in eye.room["actions"], "测试角色缺少爬树操作")
        phone = Player(port)
        stack.callback(phone.close)
        post(port, "speech", phone.token, expected=403, mode="world")
        post(port, "speech", eye.token, expected=400, mode="world", actions=["爬树"])
        post(port, "voice", eye.token, expected=503, roomKey=eye.room["voiceRoom"])
        for route in ("send", "voice", "speech"):
            request(port, "/mud/mini/" + route, b"{}" + b" " * 4095, (413,), {
                "Content-Type": "application/json", "Authorization": "Bearer " + eye.token,
            })
        turn("0" * 64, (401, 403))
        turn(eye.token, (401, 403))
        grant = post(port, "speech", eye.token, mode="world")
        ticket = grant.get("token")
        check(set(grant) == {"token"} and isinstance(ticket, str) and re.fullmatch("[0-9a-f]{64}", ticket)
              and ticket not in (eye.token, phone.token), "未取得独立语音票据")
        post(port, "poll", ticket, expected=409, after=0)
        result = turn(ticket, (200,))
        check(result == {"transcript": "爬树", "command": ""}, "转写结果有误，或调用了外部命令分类")
        turn(ticket, (401, 403, 409))
        fresh = post(port, "speech", eye.token, mode="world")["token"]
        check(fresh != ticket, "重复签发语音票据")
        verify_stream(port, audio, ticket, fresh)
        turn(fresh, (401,))
        eye.text.clear()
        eye.send("状态")
        eye.hear("生命", "语音请求后仍可正常执行游戏指令")
        session = eye.token
        eye.close()
        post(port, "speech", session, expected=409, mode="control")
    print("离线语音通过，松手前收到临时字幕，松手后定稿，WAV 与流式票据均不可重放。", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--disposable-game", required=True)
    args = parser.parse_args()
    try:
        port = local_port(args.url)
        check_stack(args.disposable_game, port)
        verify(port)
    except RuntimeError as exc:
        raise SystemExit(f"语音验证失败，{exc}") from None
    except (OSError, http.client.HTTPException, WebSocketException, subprocess.SubprocessError,
            ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"语音验证失败，连接或数据异常（{type(exc).__name__}）") from None
