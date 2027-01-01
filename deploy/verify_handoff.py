"""Exercise node ordering against the two disposable containers of ci-smoke.sh."""
import http.client
import json
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time

from verify_glasses import post
from verify_speech import check_stack, game_room, guest, test_clip, verify_stream

OLD, NEW = "a"*40, "b"*40


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=40).strip()


def port(container):
    binding = docker("port", container, "8080/tcp")
    assert re.fullmatch(r"127\.0\.0\.1:[0-9]+", binding)
    return int(binding.split(":")[1])


def wait(base, name, revision, peer, epoch):
    for _ in range(90):
        conn = http.client.HTTPConnection("127.0.0.1", base, timeout=2)
        try:
            conn.request("GET", "/mud/version.json?rollout=1")
            res = conn.getresponse()
            if res.status == 200:
                data = json.loads(res.read(2048))
                if (data["node"] == name and data["gitCommit"] == revision
                        and data["peerCommit"] == peer and data["speech"] is True
                        and data["epoch"] == epoch and time.time() - data["updated"] < 10):
                    return
        except (OSError, http.client.HTTPException):
            pass
        finally:
            conn.close()
        time.sleep(1)
    raise RuntimeError(f"{name} takeover verification timed out")


def main(prefix, directory):
    if not re.fullmatch("mud-check-[0-9]+", prefix):
        raise ValueError("Only CI nodes are supported")
    zero, one = prefix+"-g0", prefix+"-g1"
    p0, p1 = port(zero), port(one)
    for name in (zero, one):
        check_stack(name, port(name))
    root = Path(directory)
    assert json.loads((root/"new.json").read_text()) == {"gitCommit": NEW}

    def upgrade(node, name):
        # Each node mounts its own version fixture. Replace only the verified standby.
        state = json.loads(docker("exec", name, "python", "/opt/evennia/deploy/runtime/ha.py", "status"))
        if state["role"] != "standby" or state["node"] != node or state["revision"] != OLD:
            raise RuntimeError("Refusing to restart a non-standby")
        docker("stop", "-t", "35", name)
        (root/(node+".json")).write_text((root/"new.json").read_text())
        docker("start", name)
        return port(name)

    wait(p0, "g0", OLD, OLD, 1)
    device = "ci-rolling-" + secrets.token_hex(10)
    first = guest(p0, device)
    with game_room(p0, first["token"]) as room:
        p1 = upgrade("g1", one)
        wait(p0, "g0", OLD, NEW, 1)
        # The candidate is ready, but the AIUI player is still here.
        time.sleep(7)
        token = post(p0, "speech", first["token"], mode="world")["token"]
        verify_stream(p0, test_clip(), "0"*64, token)
        wait(p0, "g0", OLD, NEW, 1)
        print("Original guest and voice remained live throughout standby upgrade", flush=True)
    wait(p1, "g1", NEW, OLD, 2)
    second = guest(p1, device, first["deviceToken"])
    with game_room(p1, second["token"]) as resumed:
        assert resumed["name"] == room["name"] and resumed["place"] == room["place"]
        token = post(p1, "speech", second["token"], mode="world")["token"]
        verify_stream(p1, test_clip(), "0"*64, token)
        upgrade("g0", zero)
        wait(p1, "g1", NEW, NEW, 2)
        assert post(p1, "poll", second["token"], after=0)["messages"]
    print("Verified g1 takeover, speech, guest resume and safe g0 update", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
