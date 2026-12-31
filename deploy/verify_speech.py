"""Verify guest identities and speech on the disposable ci-smoke.sh stack only.

    python deploy/verify_speech.py "$origin" --disposable-game "$game"

Mount deploy/fixture_speech.py read-only over the image's speech/provider.py
and set STORM_SPEECH=1. This script never needs a real recording or API key.
"""

import argparse
from contextlib import ExitStack, contextmanager
import http.client
from io import BytesIO
import json
from pathlib import Path
import re
import secrets
import subprocess
import time
import wave

from websockets.exceptions import InvalidStatus, WebSocketException
from websockets.sync.client import connect

from verify_glasses import Player, gather_glasses, local_port, post


PROVIDER = "/opt/evennia/deploy/speech/provider.py"
TURN = "/mud/speech/turn"
GUEST = "/mud/mini/guest"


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
                        "import os; print(os.getenv('STORM_SPEECH') == '1' and not os.getenv('DEEPSEEK_API_KEY'))")
    check(configured == "True", "请仅启用隔离语音服务，勿配置模型密钥")


def test_clip():
    # One second of synthetic PCM, larger than the unchanged 4 KiB game limit.
    buf = BytesIO()
    with wave.open(buf, "wb") as clip:
        clip.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        clip.writeframes((b"\xe8\x03" * 40 + b"\x18\xfc" * 40) * 200)
    return buf.getvalue()


def request(port, path, body, statuses, headers=None):
    # As in verify_glasses.post, retry only explicit login throttling. Never
    # replay audio, follow redirects or print headers, tickets or bodies.
    for attempt in range(6):
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=24 if path == GUEST else 10)
        try:
            client.request("POST", path, body, headers or {"Content-Type": "application/json"})
            response = client.getresponse()
            if path != GUEST or response.status != 429 or attempt == 5:
                check(response.status in statuses, f"{path} 预期 {statuses}，实际 HTTP {response.status}")
                if response.status == 200:
                    check("no-store" in response.getheader("Cache-Control", ""), "登录与语音结果不应缓存")
                    return json.loads(response.read(4096))
                return
        finally:
            client.close()
        time.sleep(2.1)


def guest(port, device, credential=None, expected=200, **traveler):
    headers = {"Content-Type": "application/json"}
    if credential is not None:
        headers["Authorization"] = "Bearer " + credential
    body = json.dumps({"agentDeviceId": device, **traveler})
    data = request(port, GUEST, body, (expected,), headers)
    if expected == 200:
        check(set(data) == {"token", "deviceToken"}
              and all(re.fullmatch("[a-f0-9]{64}", value) for value in data.values())
              and data["token"] not in (data["deviceToken"], credential), "游客游戏与续玩凭据未分离")
    return data


@contextmanager
def game_room(port, token):
    # Wait for a real Server snapshot, even when the welcome text arrives first.
    try:
        after = 0
        deadline = time.monotonic() + 16
        while time.monotonic() < deadline:
            for item in post(port, "poll", token, after=after)["messages"]:
                after = item["id"]
                if "room" in item:
                    yield item["room"]
                    return
        raise RuntimeError("眼镜会话未收到房间快照")
    finally:
        post(port, "close", token)


def verify_guests(port, eye, phone, device, other):
    traveler = {"name": "沈听潮", "avatar": "plume", "identity": "引航员", "color": "月白"}
    phone.hear("的身份进入了世界", "微信角色名称")
    welcome = re.search(r"你以(.+?)的身份进入了世界", "\n".join(phone.text))
    check(welcome, "未收到微信角色名称")
    # The same verified Rokid subject can switch devices without changing roles.
    for navigator in (other, device):
        login = post(port, "glasses", f"{15:064x}", agentDeviceId=navigator)
        check(set(login) == {"token"}, "Rokid 登录响应不应含游客凭据")
        with game_room(port, login["token"]) as room:
            if navigator == other:
                rokid = room["name"]
            else:
                check(room["name"] == rokid, "切换设备改变了 Rokid 角色")

    first = guest(port, device, **traveler)
    token, credential = first["token"], first["deviceToken"]
    with game_room(port, token) as room:
        # The server may choose a different name if a fixture already took it.
        name = room["name"]
        check(all(room.get(k) == traveler[k] for k in ("avatar", "identity", "color")), "游客旅人选择丢失")
        guest(port, other, credential, expected=401)
        guest(port, device, token, expected=401)
        post(port, "poll", credential, expected=409, after=0)
        post(port, "send", token, expected=403, text="掌柜 你好")
        second = guest(port, device)
        check(second["deviceToken"] != credential, "仅凭设备编号取回了原游客凭据")
        with game_room(port, second["token"]) as fresh:
            check(len({name, fresh["name"], rokid, eye.room["name"], welcome[1]}) == 5,
                  "游客、微信或 Rokid 角色身份发生重叠")
            # The original guest must still be live, and the channel must be
            # valid in this room so the denial tests the actual guest policy.
            check(room["voiceRoom"] == eye.room["voiceRoom"], "游客未进入测试角色所在的海崖")
            post(port, "voice", token, expected=403, roomKey=room["voiceRoom"])
            grant = post(port, "speech", token, mode="world")
            check(set(grant) == {"token"} and re.fullmatch("[a-f0-9]{64}", grant["token"])
                  and grant["token"] not in (token, credential), "游客未取得独立的私人识别票据")
    for original, expected_name in ((first, name), (second, fresh["name"])):
        resumed = guest(port, device, original["deviceToken"])
        check(resumed["token"] != original["token"], "续玩复用了已关闭的游戏凭据")
        with game_room(port, resumed["token"]) as room:
            check(room["name"] == expected_name, "同设备的游客未能独立续玩原角色")


def verify_identities(game, device, other):
    # Read only the disposable stack's synthetic device rows. No account IDs,
    # credentials or hashes need to leave the container.
    probe = """
import re, sys
import django, evennia
django.setup()
evennia._init()
from mini.models import GlassesIdentity
from server.conf.mini_identity import device_digest

current, previous = map(device_digest, sys.argv[1:])
rows = list(GlassesIdentity.objects.filter(navigator_hash__in=[current, previous]))
guests = [row for row in rows if row.kind == "guest" and row.rokid_hash == ""]
verified = [row for row in rows if row.kind == "rokid" and row.rokid_hash == row.player_id
            and re.fullmatch("[a-f0-9]{64}", row.rokid_hash)]
print(bool(
    re.fullmatch("[a-f0-9]{64}", current) and current != previous
    and len(guests) == 2 and len(verified) == 1
    and len(rows) == len({row.player_id for row in rows}) == 3
    and all(row.navigator_hash == current for row in rows)
))
"""
    result = subprocess.check_output(
        ["docker", "exec", game, "python", "-c", probe, device, other], timeout=45, text=True,
    )
    check(result.strip().splitlines()[-1:] == ["True"], "眼镜设备与账号身份记录不符")


def verify_stream(port, audio, spent, fresh, direct=False):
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
            fields = {"submitted": "爬树", "command": ""} if direct else {"command": "爬树"}
            expect(ws, {"type": "final", "transcript": "我想爬上那棵老树。", **fields},
                   "流式最终转写或行动建议有误")


def verify(port, game):
    for path in ("/prepare", "/mud/speech/prepare", "/mud/mini/prepare", "/mud/mini/speech-action"):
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

    device = "ci-headset-" + secrets.token_hex(8)
    other = device + "-other"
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
        # WAV and WS share nginx's 2/s, burst=6 bucket. The preceding
        # authorization and replay probes can fill the entire burst.
        time.sleep(3.5)
        # The same fixture now runs under the server-execution contract.
        # No /send by the glasses: the Portal must deliver the actual world effect.
        direct = request(port, "/mud/mini/speech", b'{"mode":"world"}', (200,), {
            "Authorization": "Bearer " + eye.token, "Content-Type": "application/json",
            "X-Coast-Speech": "server-v1",
        })
        check(set(direct) == {"token"}, "内部提交凭据不得出现在客户端")
        verify_stream(port, audio, fresh, direct["token"], direct=True)
        eye.hear("你牢牢记下了小路的起点", "服务端直接执行语音爬树")
        eye.until(lambda: "北边小路" in eye.room["actions"], "语音动作没有更新场景")
        turn(direct["token"], (401,))
        print("已验证旧版建议、新版直接执行、游戏反馈及票据不可重用。", flush=True)
        eye.text.clear()
        eye.send("状态")
        eye.hear("生命", "语音请求后仍可正常执行游戏指令")
        verify_guests(port, eye, phone, device, other)
        session = eye.token
        eye.close()
        post(port, "speech", session, expected=409, mode="control")
    verify_identities(game, device, other)
    print("同设备两名游客独立续玩，与微信和 Rokid 身份隔离，允许私人识别，拒绝多人语音。", flush=True)
    print("离线语音通过，松手前收到临时字幕，松手后定稿，WAV 与流式票据均不可重放。", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--disposable-game", required=True)
    args = parser.parse_args()
    try:
        port = local_port(args.url)
        check_stack(args.disposable_game, port)
        verify(port, args.disposable_game)
    except RuntimeError as exc:
        raise SystemExit(f"语音验证失败，{exc}") from None
    except InvalidStatus as exc:
        raise SystemExit(f"语音验证失败，流式连接 HTTP {exc.response.status_code}") from None
    except (OSError, http.client.HTTPException, WebSocketException, subprocess.SubprocessError,
            ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"语音验证失败，连接或数据异常（{type(exc).__name__}）") from None
