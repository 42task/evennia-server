# /// script
# requires-python = ">=3.12"
# dependencies = ["websockets==15.0.1"]
# ///
"""Read-only CI gate for two independent Watchtower channels.

plan prints the standby to update first. taken prints the former leader to
update next. complete prints the verified leader. Only a node name goes to
stdout. A failed or inconclusive observation never authorizes a promotion.
"""

import argparse
import http.client
import json
import re
import signal
import sys
import time

from websockets.exceptions import WebSocketException
from websockets.sync.client import connect


PEER = {"g0": "g1", "g1": "g0"}
VERSION = "/mud/version.json?rollout=1"
MAX_AGE = 15
INTERVAL = 4


class Rejected(Exception):
    """Only local, fixed diagnostic labels may be printed by the CI job."""


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError
    return seconds


def unique_object(items):
    result = dict(items)
    if len(result) != len(items):
        raise Rejected("版本信息包含重复字段")
    return result


def fresh(updated):
    if type(updated) not in (int, float) or not 0 <= time.time() - updated < MAX_AGE:
        raise Rejected("版本信息缺少有效时间或已过期")


def version(host, deadline):
    # HTTPSConnection and websockets.sync 15 both reject redirects here.
    client = http.client.HTTPSConnection(host, timeout=remaining(deadline))
    try:
        client.request("GET", VERSION, headers={
            "Accept": "application/json", "Cache-Control": "no-cache, no-store, max-age=0",
            "Pragma": "no-cache",
        })
        response = client.getresponse()
        if (response.status != 200 or response.headers.get_content_type() != "application/json"
                or response.headers.get("Age", "0") != "0"):
            raise Rejected("版本接口状态、响应类型或缓存不符合要求")
        body = response.read(8193)
        if len(body) > 8192:
            raise Rejected("版本信息超过大小限制")
        data = json.loads(body.decode("utf-8"), object_pairs_hook=unique_object)
    finally:
        client.close()
    if (not isinstance(data, dict) or type(data.get("rollout")) is not int
            or data["rollout"] != 1 or data.get("speech") is not True
            or type(data.get("epoch")) is not int or data["epoch"] < 1
            or data.get("node") not in PEER or data.get("peer") != PEER[data["node"]]):
        raise Rejected("缺少有效的主备、任期、发布或语音证据")
    fresh(data.get("updated"))
    return data


def heartbeat(host, deadline):
    with connect(
        f"wss://{host}/mud/ws", origin=f"https://{host}", subprotocols=["v1.evennia.com"],
        proxy=None, open_timeout=remaining(deadline), close_timeout=0.5, ping_interval=None,
    ) as ws:
        if ws.subprotocol != "v1.evennia.com":
            raise Rejected("未协商 Evennia 协议")
        sent = False
        for _ in range(32):
            packet = json.loads(ws.recv(timeout=remaining(deadline)))
            if (not isinstance(packet, list) or len(packet) != 3
                    or not isinstance(packet[1], list) or not isinstance(packet[2], dict)):
                raise Rejected("应用心跳格式错误")
            if not sent and packet[0] == "text":
                ws.send(json.dumps(["coast_ping", [], {}]))
                sent = True
            elif sent and packet[0] == "coast_pong" and packet[1] == ["ok"]:
                return
    raise Rejected("未收到应用心跳")


def observe(args, deadline):
    primary = version("g.4mr.cn", deadline)
    node = primary["node"]
    active = args.base if args.phase == "plan" else args.commit
    standby = args.commit if args.phase == "complete" else args.base
    if ((args.phase != "plan" and node != args.node)
            or primary.get("gitCommit") != active or primary.get("peerCommit") != standby):
        raise Rejected("当前主备或版本与发布阶段不符")
    direct = f"{node}.4mr.cn"
    local = version(direct, deadline)
    if any(primary[key] != local.get(key) for key in (
        "node", "epoch", "gitCommit", "peer", "peerCommit"
    )):
        raise Rejected("入口与独立线路证据不一致")
    heartbeat(direct, deadline)
    heartbeat("g.4mr.cn", deadline)
    fresh(primary["updated"])
    fresh(local["updated"])
    remaining(deadline)
    return node, primary["epoch"]


def wait_for(args):
    deadline = time.monotonic() + args.timeout
    previous = None
    failure = "尚未取得连续两次同任期证据"
    while time.monotonic() < deadline:
        stop = min(deadline, time.monotonic() + MAX_AGE)
        try:
            # Bound DNS resolution and slow reads as well as socket operations on CI.
            signal.setitimer(signal.ITIMER_REAL, remaining(stop))
            current = observe(args, stop)
        except Rejected as exc:
            previous, failure = None, str(exc)
        except (OSError, http.client.HTTPException, WebSocketException, ValueError,
                TypeError, OverflowError, RecursionError) as exc:
            previous, failure = None, type(exc).__name__
        else:
            node, _ = current
            if args.phase == "plan" or current == previous:
                return node if args.phase == "complete" else PEER[node]
            previous, failure = current, "尚未取得连续两次同任期证据"
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        delay = deadline - time.monotonic()
        if delay <= INTERVAL:
            break
        time.sleep(INTERVAL)
    raise Rejected(failure)


def revision(value):
    if not re.fullmatch("[0-9a-f]{40}", value):
        raise argparse.ArgumentTypeError("需要 40 位小写 Git SHA")
    return value


def expire(*_):
    raise TimeoutError


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    phases = parser.add_subparsers(dest="phase", required=True)
    for phase in ("plan", "taken", "complete"):
        sub = phases.add_parser(phase)
        sub.add_argument("--commit", type=revision, required=True)
        sub.add_argument("--timeout", type=int, default=45, help="总超时秒数，默认 45")
        if phase != "complete":
            sub.add_argument("--base", type=revision, required=True)
        if phase != "plan":
            sub.add_argument("--node", choices=PEER, required=True)
    args = parser.parse_args(argv)
    if not 1 <= args.timeout <= 3600 or args.commit == getattr(args, "base", None):
        parser.error("超时必须在 1 至 3600 秒内，新旧版本必须不同")
    previous = signal.signal(signal.SIGALRM, expire)
    try:
        target = wait_for(args)
    except Rejected as exc:
        print(f"发布核验失败，{exc}", file=sys.stderr)
        return 1
    finally:
        signal.signal(signal.SIGALRM, previous)
    print(target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
