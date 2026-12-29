"""Run against a disposable CI stack only.

    python deploy/verify_glasses.py http://127.0.0.1:49152/mud/

Uses the isolated ci-identity.py identities. Device 1 shares the mini account.
Device 16 stays free for a physical test client.
"""

from collections import deque
from contextlib import ExitStack
import http.client
import json
import re
import sys
import time


CLIFF, OUTSIDE, INN = "风暴海崖", "临河客栈外", "临河客栈"


def local_port(url):
    match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{3,4})/mud/", url)
    if not match or not 1024 <= int(match[1]) <= 65535:
        raise RuntimeError("仅限隔离测试地址 http://127.0.0.1:临时端口/mud/")
    return int(match[1])


def post(port, route, token, expected=200, **body):
    # No environment proxies, redirects, credential files or user-chosen hosts.
    headers = {"Content-Type": "application/json", "Authorization": "Bearer " + token}
    for attempt in range(6):
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=24)
        try:
            client.request("POST", "/mud/mini/" + route, json.dumps(body), headers)
            response = client.getresponse()
            if response.status == expected:
                if "no-store" not in response.getheader("Cache-Control", ""):
                    raise RuntimeError(f"{route} 未禁止缓存")
                return json.loads(response.read(2 * 1024 * 1024))
            # A second run may still be inside the IP join limit. Retry only
            # explicit throttling of login/poll. Never replay an action.
            if response.status != 429 or route not in ("login", "glasses", "poll") or attempt == 5:
                raise RuntimeError(f"{route} 预期 {expected}，实际 HTTP {response.status}")
        finally:
            client.close()
        time.sleep(2.1 if route != "poll" else 0.25)


class Player:
    def __init__(self, port, device=None):
        self.port = port
        self.device = device
        route, fixture = ("login", "a" * 64) if device is None else ("glasses", f"{device:064x}")
        self.token = post(port, route, fixture)["token"]
        if not re.fullmatch(r"[a-f0-9]{64}", self.token) or self.token == fixture:
            raise RuntimeError("未获得独立游戏会话")
        self.after = 0
        self.room = None
        self.text = deque(maxlen=64)
        self.last_send = 0

    def close(self):
        if self.token:
            post(self.port, "close", self.token)
            self.token = None

    def send(self, command):
        time.sleep(max(0, 0.25 - (time.monotonic() - self.last_send)))
        post(self.port, "send", self.token, text=command)
        self.last_send = time.monotonic()

    def until(self, ready, step):
        deadline = time.monotonic() + 16
        while not ready():
            if time.monotonic() > deadline:
                raise RuntimeError(f"等待超时，{step}")
            result = post(self.port, "poll", self.token, after=self.after)
            for item in result["messages"]:
                if type(item["id"]) is not int or item["id"] <= self.after:
                    raise RuntimeError("消息序号没有递增")
                self.after = item["id"]
                if set(item) == {"id", "text"}:
                    self.text.append("".join(item["text"].split()))
                elif self.device and set(item) == {"id", "room"}:
                    self.room = item["room"]
                    if not isinstance(self.room, dict) or not isinstance(self.room.get("actions"), list):
                        raise RuntimeError("房间快照格式不正确")
                else:
                    raise RuntimeError("收到不属于当前协议的消息")

    def hear(self, phrase, step):
        self.until(lambda: any(phrase in line for line in self.text), step)

    def see(self, place, present=(), absent=()):
        def ready():
            if not self.room or self.room["place"] != place:
                return False
            players = self.room["players"]
            if not isinstance(players, list) or len(players) != len(set(players)) or self.room["name"] in players:
                raise RuntimeError("房间名单应为其他可见角色，且无重复")
            return set(present).issubset(players) and not set(absent).intersection(players)
        self.until(ready, f"{place}的同伴名单更新")

    def move(self, command, place):
        self.send(command)
        if self.device:
            self.see(place)
        else:
            self.text.clear()
            self.send("状态")
            self.hear(place + "生命", "小程序角色移动")


def gather_glasses(player):
    player.until(lambda: player.room is not None, "眼镜首次房间快照")
    if player.room["place"] == INN:
        player.move("出店", OUTSIDE)
    if player.room["place"] == OUTSIDE:
        player.move("返回海崖", CLIFF)
    player.see(CLIFF)


def gather_mini(phone, stack):
    phone.send("状态")
    places = (CLIFF, OUTSIDE, INN)
    phone.until(lambda: any(p + "生命" in line for p in places for line in phone.text), "小程序角色位置")
    start = next(p for p in places if any(p + "生命" in line for line in phone.text))
    welcome = re.search(r"你以(.+?)的身份进入了世界", "\n".join(phone.text))
    if not welcome:
        raise RuntimeError("未收到小程序角色名称")
    # verify.py checks for a persisted inn position across a CI restart.
    if start == INN:
        phone.move("出店", OUTSIDE)
        stack.callback(phone.move, "进店", INN)
    if start != CLIFF:
        phone.move("返回海崖", CLIFF)
        stack.callback(phone.move, "北", OUTSIDE)
    return welcome[1]


def verify(port):
    with ExitStack() as stack:
        eyes = []
        for device in range(2, 14):
            eye = Player(port, device)
            stack.callback(eye.close)
            gather_glasses(eye)
            eyes.append(eye)
        watcher, scout = eyes[:2]
        phone = Player(port)
        stack.callback(phone.close)
        phone_name = gather_mini(phone, stack)
        names = {eye.room["name"] for eye in eyes} | {phone_name}
        if len(names) != 13:
            raise RuntimeError("角色身份发生重叠")
        for eye in eyes:
            eye.see(CLIFF, names - {eye.room["name"]})
        print("12 个眼镜会话和 1 个小程序角色在海崖相遇，每副眼镜均看到另外 12 人。", flush=True)
        scene = scout.room.get("sceneMd5")
        if not re.fullmatch("[0-9a-f]{32}", scene or "") or any(
            eye.room.get("sceneMd5") != scene for eye in eyes
        ):
            raise RuntimeError("海崖场景图缺失或不一致")
        print("眼镜房间快照的场景图 MD5 一致。", flush=True)
        channel = scout.room.get("voiceRoom")
        if not re.fullmatch("sc_[0-9a-f]{32}", channel or "") or any(
            eye.room.get("voiceRoom") != channel for eye in eyes
        ):
            raise RuntimeError("同一房间的频道不一致")
        # The disposable stack deliberately has no live Agora keys.
        post(port, "voice", scout.token, expected=503, roomKey=channel)
        post(port, "voice", phone.token, expected=403, roomKey=channel)

        phone.send("说 海崖集合")
        for eye in eyes:
            eye.hear(phone_name + "说：「海崖集合」", "眼镜收到小程序发言")
        scout_name = scout.room["name"]
        scout.send("说 海崖收到")
        for listener in [phone, *eyes]:
            if listener is not scout:
                listener.hear(scout_name + "说：「海崖收到」", "同伴收到眼镜发言")
        print("小程序与眼镜双向发言、眼镜之间收听均通过。", flush=True)

        scout.send("爬树")
        scout.hear("你牢牢记下了小路的起点", "爬树发现北边小路")
        scout.until(lambda: "北边小路" in scout.room["actions"], "眼镜动作列表解锁北边小路")
        peers = names - {watcher.room["name"]}
        try:
            scout.move("北", OUTSIDE)
            scout.see(OUTSIDE, absent=names - {scout_name})
            watcher.see(CLIFF, peers - {scout_name}, absent={scout_name})
            if not scout.room.get("voiceRoom") or scout.room["voiceRoom"] == channel:
                raise RuntimeError("没有随地点切换语音频道")
            post(port, "voice", scout.token, expected=403, roomKey=channel)
            post(port, "voice", watcher.token, expected=403, roomKey=scout.room["voiceRoom"])
        finally:
            if scout.room["place"] == OUTSIDE:
                scout.move("返回海崖", CLIFF)
        watcher.see(CLIFF, peers)
        if scout.room.get("voiceRoom") != channel:
            raise RuntimeError("回到海崖后频道未恢复")
        print("同房频道一致，跨房申请被拒绝，未启用真实音频。", flush=True)
        print("爬树、北行、离开同伴视野、回到海崖均通过。", flush=True)

        token = scout.token
        scout.close()
        post(port, "poll", token, expected=409, after=scout.after)
        watcher.see(CLIFF, peers - {scout_name}, absent={scout_name})
    print("退出后会话失效，其他玩家的名单同步更新，测试会话已关闭。", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        raise SystemExit(0 if len(sys.argv) == 2 else 2)
    try:
        verify(local_port(sys.argv[1]))
    except RuntimeError as exc:
        raise SystemExit(f"多人验证失败，{exc}") from None
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"多人验证失败，连接或数据异常（{type(exc).__name__}）") from None
