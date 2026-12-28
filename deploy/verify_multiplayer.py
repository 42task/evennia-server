# /// script
# requires-python = ">=3.12"
# dependencies = ["websockets==15.0.1"]
# ///
"""Exercise coast lines and private castles on an empty disposable Docker stack.

Use the game and tmpfs MySQL containers from ci-smoke.sh. Start the game with
--label stormcliff.multiplayer-test=true and optionally -e STORM_LINE_CAPACITY=2.
Run 'uv run deploy/verify_multiplayer.py --disposable-game <game container>'.
The default capacity of 30 tests 32 concurrent players. Discard the stack after use.
"""

import argparse
from contextlib import ExitStack
import html
import json
import re
import secrets
import subprocess
import time

from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

from verify import expect


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def docker(*args, data=None, timeout=10):
    return subprocess.run(
        ["docker", *args], input=data, stdout=subprocess.PIPE, check=True,
        text=True, timeout=timeout,
    ).stdout.strip()


# Seed regular players in one transaction, leaving normal registration throttles
# in place. Only the credentials of this test run go through the process pipe.
SEED = """
import json, sys
import django, evennia
django.setup()
evennia._init()
from django.conf import settings
from django.db import transaction
from typeclasses.accounts import Account

db_host, accounts = json.load(sys.stdin)
if settings.DATABASES['default']['HOST'] != db_host:
    raise RuntimeError('Unexpected database')
capacity = settings.STORM_LINE_CAPACITY
if not 2 <= capacity <= 30:
    raise RuntimeError('Test requires capacity in [2, 30]')
with transaction.atomic():
    for username, password in accounts[:capacity + 2]:
        player, errors = Account.create(username=username, password=password, permissions=['Player'])
        if not player or errors or player.is_superuser or player.is_staff or len(player.characters) != 1:
            raise RuntimeError('Player fixture setup failed')
print(capacity)
"""


def prepare(game):
    def inspect(name, template):
        check(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", name), "容器名无效")
        return docker("container", "inspect", "--format", template, name)

    label = inspect(game, '{{index .Config.Labels "stormcliff.multiplayer-test"}}')
    check(label == "true", "测试容器需要 --label stormcliff.multiplayer-test=true")
    ports = json.loads(inspect(game, '{{json (index .NetworkSettings.Ports "8080/tcp")}}'))
    check(ports and len(ports) == 1 and ports[0]["HostIp"] == "127.0.0.1", "仅允许回环地址")
    port = int(ports[0]["HostPort"])
    db = docker("exec", game, "printenv", "EVENNIA_DB_HOST")
    tmpfs = json.loads(inspect(db, "{{json .HostConfig.Tmpfs}}"))
    check(tmpfs and "/var/lib/mysql" in tmpfs, "只允许临时 MySQL 测试库")
    accounts = [("Coast" + secrets.token_hex(5), "T7q" + secrets.token_hex(16)) for _ in range(32)]
    result = docker("exec", "-i", game, "python", "-c", SEED, data=json.dumps([db, accounts]), timeout=240)
    capacity = int(result.splitlines()[-1])
    return f"127.0.0.1:{port}", accounts[:capacity + 2]


CLIFF = "你立在高高的海崖上"
INN = "临河客栈的大堂里"
GATE = "老门楼眼看就要塌了"


class Player:
    def __init__(self, stack, host, credentials):
        self.name, password = credentials
        self.ws = stack.enter_context(connect(
            f"ws://{host}/mud/ws", origin=f"http://{host}", subprotocols=["v1.evennia.com"],
            proxy=None, open_timeout=10, close_timeout=3, max_queue=256,
        ))
        check(self.ws.subprotocol == "v1.evennia.com", "WebSocket 协议不匹配")
        expect(self.ws, "风暴海崖·古堡之谜")
        expect(self.ws, f"你以{self.name}的身份进入了世界", f"登录 {self.name} {password}")

    def step(self, command, *expected):
        """Use our status response as an ordered boundary, including for negative checks."""
        for text in (command, "状态"):
            self.ws.send(json.dumps(["text", [text], {}], ensure_ascii=False))
        lines = []
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            kind, args, _ = json.loads(self.ws.recv(timeout=max(0, deadline - time.monotonic())))
            if kind not in ("text", "prompt") or not args:
                continue
            line = "".join(html.unescape(re.sub(r"<[^>]*>", "", args[0])).split())
            if self.name in line and "生命" in line and "姿态" in line:
                self.status = line
                for phrase in expected:
                    check(any(phrase in s for s in lines), f"{self.name} 的「{command}」缺少「{phrase}」")
                return lines
            lines.append(line)
        raise RuntimeError(f"{self.name} 的「{command}」等待状态超时")

    def see(self, marker, present, absent):
        lines = self.step("看", marker)
        room = next(s for s in reversed(lines) if marker in s)
        for other in present:
            check(other.name in room, f"{self.name} 没看到 {other.name}")
        for other in absent:
            check(other.name not in room, f"{self.name} 错误看到了 {other.name}")

    def enter_gate(self):
        self.step("出店", "眼前是一座结实的木屋")
        self.step("南", CLIFF)
        # Falling from the bridge is random gameplay. Walk back up and retry.
        for _ in range(8):
            for _ in range(6):
                self.step("东")
                if "残破门楼" in self.status:
                    return
                if "崖壁石台" in self.status:
                    self.step("钻洞", "你钻进一片仿佛没有尽头的地下洞穴")
                    self.step("攀链", CLIFF)
                    break
                check("深渊吊桥" in self.status, "过桥时抵达了意外地点")
            else:
                raise RuntimeError("未能进入古堡")
        raise RuntimeError("过桥连续失足")


def test_lines(stack, host, accounts):
    players = []
    capacity = len(accounts) - 2
    for index, credentials in enumerate(accounts):
        player = Player(stack, host, credentials)
        players.append(player)
        player.step("教学", "欢迎来到教学世界")
        player.step("开始", CLIFF)
        player.step("分线", f"当前{1 if index < capacity else 2}线")
    a, b, c, d = players[0], players[1], players[-2], players[-1]
    a.see(CLIFF, players[1:capacity], [c, d])
    c.see(CLIFF, [d], players[:capacity])
    c.step("换线 1", "已满")
    print(f"{capacity + 2} 人同时在线，海岸自动分线及满员保护通过。", flush=True)

    for player in (a, b, c, d):
        player.step("爬树", "你牢牢记下了小路的起点")
        player.step("北", "眼前是一座结实的木屋")
        player.step("进店", INN)
        player.step("看 掌柜", "笑眯眯地擦着一只锡杯")
    a.see(INN, [b], [c, d])
    c.see(INN, [d], [a, b])
    # On a repeat run the live Server may have cached Public's subscribers
    # before our fixture process created these accounts.
    for player in (a, c):
        player.step("频道/加入 公共", "加入")
    a.step("说 店里的雨声", "店里的雨声")
    a.step("频道 公共 = 所有人听得到吗", "所有人听得到吗")
    b.step("背包", f"{a.name}说：「店里的雨声」")
    lines = c.step("背包", "所有人听得到吗")
    check(all("店里的雨声" not in s for s in lines), "跨线听到了房间发言")
    reward = a.step("取武器", "你从桶里挑出一件兵器")
    weapon = re.search(r"兵器——([一-鿿]+)。", "".join(reward))
    check(weapon, "无法识别武器")
    item = weapon[1]
    a.step(f"给 {item} = {c.name}", "找不到")
    a.step("背包", "随身物品" + item)
    c.step("背包", "背包空空如也")

    b.ws.send(json.dumps(["websocket_close", [], {}]))
    b.ws.close()
    for _ in range(30):
        roster = a.step("在线", "在线旅人")
        if not any(b.name in s for s in roster if "在线旅人" in s):
            break
        time.sleep(0.1)
    else:
        raise RuntimeError("断开连接后未释放名额")
    c.step("换线 1", "已切换到海岸1线")
    c.step(f"换线 {d.name}", "已切换到海岸2线")
    c.step(f"换线 {a.name}", "已切换到海岸1线")
    b = Player(stack, host, accounts[1])
    b.step("分线", "当前2线")
    a.see(INN, [c], [b, d])
    b.see(INN, [d], [a, c])
    c.step("说 一起冒险", "一起冒险")
    a.step(f"给 {item} = {c.name}", f"{c.name}说：「一起冒险」", "交给了" + c.name)
    a.step("背包", "背包空空如也")
    c.step("背包", a.name + "给了你", "随身物品" + item)
    print("同线交流赠物、跨线隔离、公共频道、换线及重登分流通过。", flush=True)
    return a, c, b, d


def test_castles(a, c, b, d):
    for leader, friend in ((a, c), (b, d)):
        leader.step("邀请 " + friend.name, "发出组队邀请")
        friend.step("接受邀请", leader.name + "邀请你", "加入了队伍")
        leader.step("队伍", "队员" + friend.name)
        leader.step("队聊 桥上小心", "桥上小心")
        friend.step("队伍", f"【队伍】{leader.name}：桥上小心")
        leader.enter_gate()
        friend.enter_gate()
    for left, right in (([a, c], [b, d]), ([b, d], [a, c])):
        left[0].see(GATE, [left[1]], right)
        left[1].see(GATE, [left[0]], right)
    for friend in (c, d):
        friend.step("离队", "已离开队伍")
    c.see(GATE, [d], [a, b])
    d.see(GATE, [c], [a, b])
    a.see(GATE, [], [b, c, d])
    b.see(GATE, [], [a, c, d])
    print("两支队伍独立进堡，离队者回到公共门楼，队长留在各自副本。", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disposable-game", required=True, help="带有测试标签的本机临时容器")
    host, accounts = prepare(parser.parse_args().disposable_game)
    with ExitStack() as stack:
        test_castles(*test_lines(stack, host, accounts))


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        raise SystemExit(f"多人验证失败，{exc}") from None
    except (OSError, subprocess.SubprocessError, WebSocketException, TypeError, ValueError) as exc:
        raise SystemExit(f"多人验证失败，请检查测试环境（{type(exc).__name__}）") from None
