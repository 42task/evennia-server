"""Run as the unprivileged container entrypoint with mygame as working directory."""

import os
import signal
import subprocess
import sys
import time
from importlib.util import find_spec
from pathlib import Path

from healthcheck import healthy


STOPPING = False


def request_stop(signum, frame):
    global STOPPING
    STOPPING = True


def start(*command):
    return subprocess.Popen(command, stdin=subprocess.DEVNULL, start_new_session=True)


def start_speech():
    # The RTC process never receives NPC, database or game login credentials.
    deploy = Path(__file__).resolve().parent.parent
    if str(deploy) not in sys.path:
        sys.path.insert(0, str(deploy))
    from speech import matcher

    env = {k: v for k, v in os.environ.items() if k in {
        "STORM_SPEECH", "STORM_SPEECH_DAILY_LIMIT", "AGORA_APP_ID", "AGORA_APP_CERTIFICATE",
        "AGORA_CUSTOMER_ID", "AGORA_CUSTOMER_SECRET",
    }}
    env.update(PYTHONPATH=os.pathsep.join((str(deploy), str(deploy / "vendor"))), HOME="/tmp")
    if os.environ.get("WORLD_NODE"):
        env["SPEECH_ROLLOUT_GUARD"] = "1"
    with matcher.channels() as fds:
        env["SPEECH_MATCH_FDS"] = " ".join(map(str, fds))
        return subprocess.Popen([sys.executable, "-B", "-m", "speech.server"], env=env, cwd="/tmp",
                                pass_fds=fds, start_new_session=True, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def stop(children):
    # Portal first asks the Server to shut down cleanly over AMP. If AMP is
    # unavailable, signal the Server directly after a short grace period.
    for name, process in children.items():
        if process.poll() is None and name != "server":
            if name == "prepare":
                os.killpg(process.pid, signal.SIGTERM)  # includes world.provision
            else:
                process.terminate()
    server = children.get("server")
    if server is not None:
        try:
            server.wait(timeout=4)
        except subprocess.TimeoutExpired:
            server.terminate()
    deadline = time.monotonic() + 3
    for process in children.values():
        try:
            process.wait(timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()


def lease_fresh():
    if not os.environ.get("WORLD_NODE"):
        return True
    try:
        epoch, stamp = Path("/tmp/world_lease").read_text().split()
        return epoch == os.environ["WORLD_EPOCH"] and 0 <= time.monotonic() - float(stamp) < 16
    except (OSError, KeyError, ValueError):
        return False


def supervise(children):
    prepare = Path(__file__).with_name("prepare.py")
    children["prepare"] = start(sys.executable, prepare)
    while children["prepare"].poll() is None and not STOPPING:
        if not lease_fresh():
            return 1
        time.sleep(0.2)
    if STOPPING or not lease_fresh():
        return 0
    if children.pop("prepare").returncode:
        return 1

    # These are the two Twisted applications started by Evennia 6.1's launcher.
    # Keep both in the foreground so either exiting is visible to the container.
    server_dir = Path(find_spec("evennia").origin).parent / "server"
    for name, source in (("portal", "portal/portal.py"), ("server", "server.py")):
        children[name] = start(
            "twistd", "--nodaemon", "--pidfile=", f"--python={server_dir / source}",
            f"--logger=evennia.utils.logger.Get{name.title()}LogObserver",
        )
    children["nginx"] = start(
        "nginx", "-c", "/opt/evennia/deploy/webproxy/nginx.conf", "-g", "daemon off;"
    )

    next_check = time.monotonic() + 2
    deadline = time.monotonic() + 90
    next_speech_start = 0
    while not STOPPING:
        if not lease_fresh():
            return 1
        # Optional speech failures must not disconnect players or restart the game.
        if os.environ.get("STORM_SPEECH") == "1":
            worker = children.get("speech")
            if worker is not None and worker.poll() is not None:
                print("Speech unavailable, retrying in 30 seconds", file=sys.stderr)
                children.pop("speech")
                next_speech_start = time.monotonic() + 30
            if "speech" not in children and time.monotonic() >= next_speech_start:
                try:
                    children["speech"] = start_speech()
                except OSError:
                    next_speech_start = time.monotonic() + 30
        for name, process in children.items():
            if name != "speech" and process.poll() is not None:
                print(f"{name} exited unexpectedly ({process.returncode})", file=sys.stderr)
                return 1
        if time.monotonic() >= next_check:
            if healthy():
                deadline = time.monotonic() + 45
            elif time.monotonic() >= deadline:
                print("Evennia failed repeated health checks.", file=sys.stderr)
                return 1
            next_check = time.monotonic() + 10
        time.sleep(0.25)
    return 0


def main():
    if os.geteuid() == 0 or not Path("server/conf/settings.py").is_file():
        raise SystemExit("Run as an unprivileged user from the game directory.")
    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    os.environ["DJANGO_SETTINGS_MODULE"] = "server.conf.settings"
    os.environ["PYTHONPATH"] = os.getcwd() + os.pathsep + os.environ.get("PYTHONPATH", "")
    os.environ["PYTHONUNBUFFERED"] = "1"
    children = {}
    try:
        return supervise(children)
    finally:
        stop(children)


if __name__ == "__main__":
    raise SystemExit(main())
