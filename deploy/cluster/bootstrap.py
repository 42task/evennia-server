"""One-time supervisor installation. Verify the opposite game line twice."""
import http.client
import json
import re
import sys
import time

from verify_rollout import PEER, heartbeat


def check(live, commit):
    if live not in PEER or not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("Invalid bootstrap request")
    for i in range(2):
        for name in ("g", live, PEER[live]):
            host = name + ".4mr.cn"
            conn = http.client.HTTPSConnection(host, timeout=8)
            try:
                conn.request("GET", "/mud/version.json", headers={"Cache-Control": "no-cache"})
                res = conn.getresponse()
                if name == PEER[live]:
                    if res.status != 503:
                        raise SystemExit("Cannot verify that the target is off traffic")
                    continue
                if res.status != 200 or json.loads(res.read(4096)).get("gitCommit") != commit:
                    raise SystemExit("Live world version mismatch")
            finally:
                conn.close()
            heartbeat(host, time.monotonic()+10)
        if i == 0:
            time.sleep(4)


if __name__ == "__main__":
    check(*sys.argv[1:])
