# /// script
# requires-python = ">=3.12"
# dependencies = ["websockets==15.0.1"]
# ///
"""Verify /mud/ with Python 3.12 and websockets==15.0.1.

Default mode checks the release, web client and anonymous welcome/help text.
Use create and resume on a disposable, loopback-only CI deployment, sharing a
new private --state file across the restart. Never archive that file.
"""

import argparse
import hashlib
import html
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import time
from urllib.parse import urlsplit

from websockets.exceptions import WebSocketException
from websockets.sync.client import connect


def fetch(base, path, content_types):
    client = http.client.HTTPSConnection if base.scheme == "https" else http.client.HTTPConnection
    http_conn = client(base.hostname, base.port, timeout=10)
    try:
        http_conn.request("GET", path, headers={"Cache-Control": "no-cache"})
        response = http_conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"{path} 返回 HTTP {response.status}")
        if response.headers.get_content_type() not in content_types:
            raise RuntimeError(f"{path} 响应类型与预期不符")
        return response.read(512 * 1024).decode("utf-8")
    finally:
        http_conn.close()


def check_client(base, expected):
    version = json.loads(fetch(base, "/mud/version.json", {"application/json"}))
    if not isinstance(version, dict) or version.get("gitCommit") != expected:
        raise RuntimeError("version.json 的 gitCommit 与预期版本不符")
    scenes = list((Path(__file__).resolve().parents[1] / "mygame/mini/scenes").glob("*.json"))
    if not scenes:
        raise RuntimeError("缺少场景图")
    for scene in scenes:
        data = fetch(base, "/mud/static/scenes/" + scene.name, {"application/json"}).encode("utf-8")
        if hashlib.md5(data, usedforsecurity=False).hexdigest() != scene.stem or data != scene.read_bytes():
            raise RuntimeError(f"场景图与版本不符 {scene.name}")
    # A parent application's HTML fallback can also return 200. Check both
    # the client markup and that the proxy serves JavaScript at these paths.
    page = fetch(base, "/mud/", {"text/html"})
    if 'lang="zh-CN"' not in page or 'data-websocket-url="wss://g.4mr.cn/mud/ws"' not in page:
        raise RuntimeError("中文网页或 WebSocket 地址与预期不符")
    for script, marker in (
        ("webclient/js/evennia.js", "Evennia"),
        ("connection.js", "v1.evennia.com"),
        ("client_zh.js", "主窗口"),
    ):
        path = "/mud/static/" + script
        if f'src="{path}"' not in page or marker not in fetch(
            base, path, {"application/javascript", "text/javascript"}
        ):
            raise RuntimeError(f"缺少客户端资源 {path}")


def expect(ws, expected, command=None):
    """Ignore unrelated events and room chatter. Never print command arguments or raw replies."""
    label = command.split()[0] if command else "欢迎页"
    if command:
        ws.send(json.dumps(["text", [command], {}], ensure_ascii=False))
    deadline = time.monotonic() + 15
    try:
        while time.monotonic() < deadline:
            kind, args, _ = json.loads(ws.recv(timeout=max(0, deadline - time.monotonic())))
            if kind not in ("text", "prompt") or not args:
                continue
            text = html.unescape(re.sub(r"<[^>]*>", "", args[0]))
            text = "".join(text.split())
            if expected in text:
                return text
    except TimeoutError:
        pass
    raise RuntimeError(f"「{label}」未返回预期的中文内容")


def mini_request(base, action, status, token=None, **data):
    cls = http.client.HTTPSConnection if base.scheme == "https" else http.client.HTTPConnection
    client = cls(base.hostname, base.port, timeout=24)
    try:
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        client.request("POST", f"/mud/mini/{action}", json.dumps(data), headers)
        response = client.getresponse()
        if response.status != status or "no-store" not in response.getheader("Cache-Control", ""):
            raise RuntimeError(f"小程序 {action} 预期 {status}，实际 HTTP {response.status}")
        return json.loads(response.read())
    finally:
        client.close()


def check_mini(base, mode):
    mini_request(base, "login", 401)
    if mode == "read":
        return
    # Only run fixture credentials against the disposable local deployment.
    mini_request(base, "login", 401, "c" * 64)
    mini_request(base, "login", 403, "b" * 64)
    mini_request(base, "login", 400, "a" * 64, openid="ignored")
    token = mini_request(base, "login", 200, "a" * 64)["token"]
    if not re.fullmatch(r"[a-f0-9]{64}", token) or token == "a" * 64:
        raise RuntimeError("未建立独立游戏会话")
    after = 0

    def wait_for(phrase, command=None):
        nonlocal after
        if command:
            mini_request(base, "send", 200, token, text=command)
        deadline = time.monotonic() + 14
        while time.monotonic() < deadline:
            messages = mini_request(base, "poll", 200, token, after=after)["messages"]
            for item in messages:
                if item["id"] <= after:
                    raise RuntimeError("游戏消息序号重复")
                after = item["id"]
                if phrase in "".join(item["text"].split()):
                    return
        raise RuntimeError(f"未收到小程序游戏内容「{phrase}」")

    if mode == "create":
        wait_for("你立在高高的海崖上")
        wait_for("你牢牢记下了小路的起点", "爬树")
        wait_for("眼前是一座结实的木屋", "北")
        wait_for("临河客栈的大堂里", "进店")
    wait_for("掌柜笑眯眯地擦着一只锡杯", "看 掌柜")
    mini_request(base, "close", 200, token)
    mini_request(base, "poll", 409, token, after=after)
    print("小程序身份、手机号、首次入场或重启续玩、指令和退出验证通过。", flush=True)


def check_atlas(ws):
    """The same real character must remember the whole route after restart."""
    ws.send(json.dumps(["coast_room", [], {}]))
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        kind, args, _ = json.loads(ws.recv(timeout=max(0, deadline - time.monotonic())))
        if kind == "coast_room" and args:
            room = json.loads(args[0])
            if room.get("place") != "临河客栈" or room.get("exploredRooms") != [
                "虚空大厅", "序章", "风暴海崖", "临河客栈外", "临河客栈"
            ]:
                raise RuntimeError("角色当前位置或已探索区域不符")
            print("角色地图与五处实际到达的地点完全一致。", flush=True)
            return
    raise RuntimeError("未收到角色地图")


def play(ws, mode, state):
    if mode == "create":
        user = "MudCI" + secrets.token_hex(6)
        password = "Ci7" + secrets.token_hex(16)
        expect(ws, f"确认创建账号「{user}」", f"注册 {user} {password}")
        expect(ws, "账号创建成功", "是")
    else:
        saved = json.loads(state.read_text(encoding="utf-8"))
        user, password, weapon = saved["user"], saved["password"], saved["weapon"]
        if not (re.fullmatch(r"MudCI[0-9a-f]{12}", user)
                and re.fullmatch(r"Ci7[0-9a-f]{32}", password)
                and re.fullmatch(r"[\u4e00-\u9fff]+", weapon)):
            raise RuntimeError("测试进度文件无效")

    expect(ws, f"你以{user}的身份进入了世界", f"登录 {user} {password}")
    if mode == "create":
        expect(ws, "欢迎来到教学世界", "教学")
        expect(ws, "你立在高高的海崖上", "开始")
        expect(ws, "你牢牢记下了小路的起点", "爬树")
        expect(ws, "眼前是一座结实的木屋", "北")
        expect(ws, "临河客栈的大堂里", "进店")
        reward = expect(ws, "你从桶里挑出一件兵器", "取武器")
        match = re.search(r"兵器——([\u4e00-\u9fff]+)。", reward)
        if not match:
            raise RuntimeError("无法识别领取的武器")
        weapon = match[1]

    # The disposable CI environment has no provider key. Verify the actual
    # command routes on both sides of a restart, without a billable call.
    expect(ws, "掌柜笑眯眯地擦着一只锡杯", "看 掌柜")
    expect(ws, "可对话掌柜（可传音）", "对话")
    expect(ws, "已清空你与掌柜的本地对话记忆", "对话 掌柜 清空记忆")
    expect(ws, "这里没有这个交谈对象", "幽灵 你好")
    expect(ws, "交谈不会让幽灵停止攻击", "帮助 对话")
    print("NPC 列表、独立记忆清除、幽灵同场限制与帮助检查通过。", flush=True)
    expect(ws, "临河客栈生命20／20", "状态")
    expect(ws, "随身物品" + weapon, "背包")
    check_atlas(ws)
    if mode == "create":
        with open(state, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
            json.dump({"user": user, "password": password, "weapon": weapon}, f)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="游戏入口，例如 http://127.0.0.1:8080/mud/")
    parser.add_argument("--commit", required=True, help="预期的完整 gitCommit")
    parser.add_argument("--mode", choices=("read", "create", "resume"), default="read")
    parser.add_argument("--state", type=Path, help="仅供本机 CI 保存测试账号和武器")
    args = parser.parse_args()
    base = urlsplit(args.url)
    if (not base.hostname or base.scheme not in ("http", "https") or base.path.rstrip("/") != "/mud"
            or base.username is not None or base.query or base.fragment or not args.commit.strip()):
        parser.error("需要有效的 /mud/ 地址和版本号")
    local = base.hostname in ("127.0.0.1", "localhost", "::1")
    if not local and base.scheme != "https":
        parser.error("远程只读验证要求 HTTPS")
    if args.mode != "read":
        if not (local and base.scheme == "http" and args.state):
            parser.error("注册和进度检查仅允许本机 HTTP 测试环境，并要求 --state")
        if args.mode == "create" and args.state.exists():
            parser.error("测试进度文件已存在，请使用新路径")
    elif args.state:
        parser.error("只读模式无需 --state")

    check_client(base, args.commit)
    check_mini(base, args.mode)
    print("镜像版本匹配。中文网页和客户端脚本检查通过。", flush=True)
    protocol = "wss" if base.scheme == "https" else "ws"
    with connect(
        f"{protocol}://{base.netloc}/mud/ws", origin=f"{base.scheme}://{base.netloc}",
        subprotocols=["v1.evennia.com"], proxy=None, open_timeout=10, close_timeout=3,
    ) as ws:
        cookies = ws.response.headers.get_all("Set-Cookie")
        if not any(c.startswith("mud_sessionid=") and "HttpOnly" in c and "Secure" in c
                   and "Path=/mud/" in c for c in cookies):
            raise RuntimeError("游戏握手没有返回受保护的浏览器会话")
        if ws.subprotocol != "v1.evennia.com":
            raise RuntimeError("未协商 Evennia WebSocket 协议")
        expect(ws, "风暴海崖·古堡之谜")
        expect(ws, "输入「读屏」可切换读屏模式", "帮助")
        print("匿名 WebSocket 欢迎页和中文帮助检查通过。", flush=True)
        if args.mode != "read":
            play(ws, args.mode, args.state)
            print("注册与教学流程通过。" if args.mode == "create" else "重启后登录和进度恢复通过。")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        raise SystemExit(f"验证失败，{exc}") from None
    except (OSError, http.client.HTTPException, WebSocketException, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"验证失败，连接或数据异常（{type(exc).__name__}）") from None
