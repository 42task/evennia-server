"""Run one Evennia world across two candidates. No cloud or Docker privileges."""

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import subprocess
import sys
import time

import MySQLdb
from websockets.sync.client import connect

NODE = os.environ["WORLD_NODE"]
STATE = Path("/tmp/world_role")
STAMP = Path("/tmp/world_lease")
CONTROL = Path("/tmp/world_handoff.sock")
VERSION = Path("/opt/evennia/deploy/webproxy/version.json")
LOCK = "evennia.world.v1"
TABLE = "stormcliff_world_lease"
STOP = False
SCHEMA = """
CREATE TABLE IF NOT EXISTS stormcliff_world_lease (
    id TINYINT PRIMARY KEY,
    epoch BIGINT UNSIGNED NOT NULL,
    owner CHAR(2) NOT NULL,
    term CHAR(32) NOT NULL DEFAULT '',
    valid_until DATETIME(6) NOT NULL,
    planned BOOLEAN NOT NULL DEFAULT FALSE
) ENGINE=InnoDB
"""


def stop(*_):
    global STOP
    STOP = True


def write(path, value):
    temp = path.with_suffix(".new")
    temp.write_text(value)
    temp.replace(path)


def status(role):
    write(STATE, f"{role} {time.monotonic()}")


def current_role():
    role, stamp = STATE.read_text().split()
    if role not in ("active", "standby", "starting") or not 0 <= time.monotonic() - float(stamp) < 16:
        sys.exit(1)
    if role == "active":
        from healthcheck import healthy
        if not healthy():
            sys.exit(1)
    return role


def describe():
    role = current_role()
    epoch = None
    if role == "active":
        value, stamp = STAMP.read_text().split()
        epoch = int(value)
        if epoch < 1 or not 0 <= time.monotonic() - float(stamp) < 16:
            raise SystemExit(1)
    revision = json.loads(VERSION.read_text())["gitCommit"]
    return dict(node=NODE, role=role, epoch=epoch, revision=revision, handoff=True,
                speech_enabled=os.getenv("STORM_SPEECH") == "1")


def handoff(epoch, peer):
    """The CLI never owns a DB connection. Only the elected supervisor can release."""
    if epoch < 1 or peer == NODE or os.getenv("WORLD_ROLLOUT") == "1":
        return 2
    deadline = time.monotonic() + 35
    try:
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(10)
            client.connect(str(CONTROL))
            client.sendall(f"{epoch} {peer} {time.monotonic()}\n".encode())
            with client.makefile("rb") as response:
                reply = response.readline(32)
                if reply == b"busy\n":
                    print("busy")
                    return 3
                if reply != b"accepted\n":
                    return 1
                print("accepted", flush=True)
                client.settimeout(max(0, deadline - time.monotonic()))
                if response.readline(32) == b"released\n":
                    print("released")
                    return 0
    except OSError:
        pass
    return 1


def listen(cleanup):
    """Only the local active container accepts handoffs, one per elected term."""
    # Enforce this in the supervisor too, independently of the CLI's environment.
    # Automated channels must present a matching, live peer advertisement.
    if os.getenv("WORLD_ROLLOUT") == "1":
        return None
    try:
        CONTROL.unlink(missing_ok=True)
        listener = cleanup.enter_context(socket.socket(socket.AF_UNIX))
        listener.bind(str(CONTROL))
        cleanup.callback(CONTROL.unlink, missing_ok=True)
        CONTROL.chmod(0o600)
        listener.listen(1)
        listener.setblocking(False)
        return listener
    except OSError:
        # An unavailable operator channel must never evict a healthy world.
        print(f"{NODE} handoff unavailable", flush=True)


def rollout(cur, epoch=None):
    if os.getenv("WORLD_ROLLOUT") != "1":
        return False
    try:
        from rollout import advertise, request
        if epoch is None:
            advertise(cur, NODE)
        else:
            return request(cur, NODE, epoch) is True
    except Exception as exc:
        print(f"{NODE} rollout unavailable: {type(exc).__name__}", flush=True)
    return False


def accept_handoff(listener, epoch, healthy, automatic, cleanup):
    """Return (accepted, optional CLI socket). Never queue work into a later term."""
    conn = None
    if listener is not None and os.getenv("WORLD_ROLLOUT") != "1":
        try:
            conn, _ = listener.accept()
        except OSError:
            pass
    if not healthy or STOP or (conn is None and not automatic):
        if conn is not None:
            conn.close()
        return False, None
    with ExitStack() as attempt:
        try:
            if conn is not None:
                attempt.enter_context(conn)
                conn.settimeout(0.25)
                request = conn.recv(96).decode("ascii")
                expected = "g1" if NODE == "g0" else "g0"
                match = re.fullmatch(rf"{epoch} {expected} ([0-9]+\.[0-9]+)\n", request)
                if not match or not 0 <= time.monotonic() - float(match[1]) < 9:
                    return False, None
            from server.conf.rollout_gate import exclusive
            guard = exclusive()
            if guard is None:
                if conn is not None:
                    conn.sendall(b"busy\n")
                return False, None
            attempt.callback(guard.close)
            if STOP:
                return False, None
            if conn is not None:
                conn.sendall(b"accepted\n")
        except Exception as exc:
            print(f"{NODE} refused handoff: {type(exc).__name__}", flush=True)
            return False, None
        cleanup.enter_context(attempt.pop_all())
        return True, conn


def database():
    db = MySQLdb.connect(
        host=os.environ["EVENNIA_DB_HOST"], user="evennia",
        passwd=os.environ["EVENNIA_DB_PASSWORD"], db="evennia",
        connect_timeout=4, read_timeout=6, write_timeout=4,
        multi_statements=False, autocommit=True,
    )
    try:
        with db.cursor() as cur:
            cur.execute("SET SESSION wait_timeout=30")
            cur.execute("SET SESSION innodb_lock_wait_timeout=4")
            cur.execute("SELECT application FROM stormcliff_deployment LIMIT 2")
            if cur.fetchall() != (("stormcliff-zh-v1",),):
                raise RuntimeError("Wrong deployment")
            cur.execute("SELECT 1 FROM mini_miniplayer LIMIT 0")
            cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() "
                        "AND table_type='BASE TABLE' AND engine <> 'InnoDB'")
            if cur.fetchone() != (0,):
                raise RuntimeError("HA requires transactional tables")
        return db
    except BaseException:
        db.close()
        raise


def claim(cur):
    # Only g0 initializes the lease. During rollout g1 must wait for the
    # previous manual world to be stopped and replaced by the fenced g0.
    cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() "
                "AND table_name=%s AND engine='InnoDB'", (TABLE,))
    exists = cur.fetchone() == (1,)
    if not exists and NODE != "g0":
        return None
    if exists:
        cur.execute("SELECT valid_until<=UTC_TIMESTAMP(6) FROM stormcliff_world_lease WHERE id=1")
        row = cur.fetchone()
        if row is None:
            raise RuntimeError("Missing lease row")
        if row == (0,):
            return None
    cur.execute("SELECT GET_LOCK(%s,0)", (LOCK,))
    if cur.fetchone() != (1,):
        return None
    # The caller closes this session on any error. Never reconnect it.
    if not exists:
        cur.execute(SCHEMA)
        cur.execute("INSERT INTO stormcliff_world_lease "
                    "(id,epoch,owner,valid_until) VALUES(1,0,'g0',UTC_TIMESTAMP(6))")
    term = secrets.token_hex(16)
    # Drain previous writers' FOR SHARE locks before granting a new term.
    # Prefer the peer after a crash, the incumbent after a planned refresh.
    cur.execute("""
        UPDATE stormcliff_world_lease
           SET epoch=epoch+1, owner=%s, term=%s, valid_until=UTC_TIMESTAMP(6)+INTERVAL 24 SECOND, planned=0
         WHERE id=1 AND valid_until<=UTC_TIMESTAMP(6)
           AND (epoch=0 OR (planned=1 AND owner=%s) OR (planned=0 AND owner<>%s)
                OR valid_until<=UTC_TIMESTAMP(6)-INTERVAL 15 SECOND)
    """, (NODE, term, NODE, NODE))
    if cur.rowcount == 1:
        cur.execute("SELECT epoch FROM stormcliff_world_lease WHERE id=1 AND term=%s", (term,))
        return cur.fetchone()[0], term
    cur.execute("SELECT RELEASE_LOCK(%s)", (LOCK,))
    return None


def renew(cur, epoch, term):
    stamp = time.monotonic()
    cur.execute("""
        UPDATE stormcliff_world_lease SET valid_until=UTC_TIMESTAMP(6)+INTERVAL 24 SECOND
        WHERE id=1 AND owner=%s AND epoch=%s AND term=%s AND valid_until>UTC_TIMESTAMP(6)
          AND IS_USED_LOCK(%s)=CONNECTION_ID()
    """, (NODE, epoch, term, LOCK))
    if cur.rowcount != 1 or time.monotonic() - stamp > 6:
        raise RuntimeError("Lease lost")
    write(STAMP, f"{epoch} {stamp}")


def responsive():
    # Probe Portal -> Server with no Django session, account or game action.
    try:
        deadline = time.monotonic() + 4
        with connect("ws://127.0.0.1:4002/?&&web", proxy=None, open_timeout=2,
                     close_timeout=0.4, subprotocols=["v1.evennia.com"]) as ws:
            for _ in range(16):
                kind, args, _ = json.loads(ws.recv(timeout=max(0, deadline-time.monotonic())))
                if kind == "text":
                    ws.send(json.dumps(["coast_ping", [], {}]))
                    break
            for _ in range(16):
                if json.loads(ws.recv(timeout=max(0, deadline-time.monotonic())))[0] == "coast_pong":
                    return True
    except Exception:
        return False
    return False


def lead(cur, epoch, term):
    with ExitStack() as cleanup:
        transfer, conn = supervise(cur, epoch, term, cleanup)
        if transfer:
            # Only two candidates. The peer gets first refusal for 15s,
            # then this supervisor can safely recover if the peer is down.
            cur.execute("UPDATE stormcliff_world_lease SET planned=0, valid_until=UTC_TIMESTAMP(6) "
                        "WHERE id=1 AND owner=%s AND epoch=%s AND term=%s AND valid_until>UTC_TIMESTAMP(6) "
                        "AND IS_USED_LOCK(%s)=CONNECTION_ID()", (NODE, epoch, term, LOCK))
            if cur.rowcount != 1:
                raise RuntimeError("Handoff lease lost")
            cur.execute("SELECT RELEASE_LOCK(%s)", (LOCK,))
            if cur.fetchone() != (1,):
                raise RuntimeError("Handoff release failed")
            print(f"{NODE} released epoch={epoch} to peer", flush=True)
            if conn is not None:
                try:
                    conn.sendall(b"released\n")
                except OSError:
                    pass  # Do not retry a committed handoff if the caller disconnected.
        elif STOP:
            cur.execute("UPDATE stormcliff_world_lease SET planned=1, valid_until=UTC_TIMESTAMP(6) "
                        "WHERE id=1 AND owner=%s AND epoch=%s AND term=%s AND valid_until>UTC_TIMESTAMP(6)",
                        (NODE, epoch, term))


def supervise(cur, epoch, term, cleanup):
    renew(cur, epoch, term)
    print(f"{NODE} starting fenced world epoch={epoch}", flush=True)
    status("starting")
    child = subprocess.Popen([sys.executable, str(Path(__file__).with_name("entrypoint.py"))],
                             env=dict(os.environ, WORLD_EPOCH=str(epoch), WORLD_TERM=term))
    try:
        started = time.monotonic()
        next_probe = started + 6
        ready = False
        failures = 0
        transfer, conn = False, None
        while not STOP:
            if child.poll() is not None:
                raise RuntimeError("World exited")
            renew(cur, epoch, term)
            if time.monotonic() >= next_probe:
                if responsive():
                    failures = 0
                    if not ready:
                        print(f"{NODE} active epoch={epoch}, game heartbeat OK", flush=True)
                        listener = listen(cleanup)
                        ready = True
                elif ready:
                    failures += 1
                    if failures >= 3:
                        raise RuntimeError("Game heartbeat failed")
                elif time.monotonic() - started > 120:
                    raise RuntimeError("Game startup timed out")
                next_probe = time.monotonic() + (12 if ready else 4)
            status("active" if ready else "starting")
            if ready:
                automatic = failures == 0 and rollout(cur, epoch)
                transfer, conn = accept_handoff(listener, epoch, failures == 0, automatic, cleanup)
                if transfer:
                    STATE.unlink(missing_ok=True)
                    break
            pause(3)
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                result = child.wait(timeout=14)
            except subprocess.TimeoutExpired:
                # Exit container to reap any orphaned subprocesses.
                child.kill()
                child.wait()
                raise SystemExit(1)
        else:
            result = child.returncode
        STAMP.unlink(missing_ok=True)
    if transfer and result != 0:
        raise RuntimeError("Unclean world exit")
    return transfer, conn


def pause(seconds):
    for _ in range(seconds * 4):
        if STOP:
            return
        time.sleep(0.25)


def run():
    if NODE not in ("g0", "g1") or len(os.environ["EVENNIA_SECRET_KEY"]) < 50:
        raise SystemExit("Invalid HA configuration")
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    STAMP.unlink(missing_ok=True)
    while not STOP:
        db = None
        try:
            db = database()
            with db.cursor() as cur:
                print(f"{NODE} database verified, standby", flush=True)
                while not STOP:
                    rollout(cur)
                    grant = claim(cur)
                    if grant is not None:
                        if not STOP:
                            lead(cur, *grant)
                        break
                    status("standby")
                    pause(4)
        except Exception as exc:
            print(f"{NODE} fail closed: {type(exc).__name__}", flush=True)
        finally:
            STATE.unlink(missing_ok=True)
            if db is not None:
                db.close()
        pause(4)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("check")
    commands.add_parser("status")
    transfer = commands.add_parser("handoff")
    transfer.add_argument("--epoch", required=True, type=int)
    transfer.add_argument("--peer", required=True, choices=("g0", "g1"))
    args = parser.parse_args()
    if not args.command:
        run()
    elif args.command == "handoff":
        return handoff(args.epoch, args.peer)
    else:
        try:
            if args.command == "check":
                print(NODE, current_role())
            else:
                print(json.dumps(describe()))
        except (ValueError, KeyError, OSError):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
