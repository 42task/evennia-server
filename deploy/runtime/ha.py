"""Run one Evennia world across two candidates. No cloud or Docker privileges."""

import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import time

import MySQLdb
from websockets.sync.client import connect

NODE = os.environ["WORLD_NODE"]
STATE = Path("/tmp/world_role")
STAMP = Path("/tmp/world_lease")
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


def check():
    role, stamp = STATE.read_text().split()
    if role not in ("active", "standby", "starting") or not 0 <= time.monotonic() - float(stamp) < 16:
        sys.exit(1)
    if role == "active":
        from healthcheck import healthy
        if not healthy():
            sys.exit(1)
    print(NODE, role)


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
        while not STOP:
            if child.poll() is not None:
                raise RuntimeError("World exited")
            renew(cur, epoch, term)
            if time.monotonic() >= next_probe:
                if responsive():
                    failures = 0
                    if not ready:
                        print(f"{NODE} active epoch={epoch}, game heartbeat OK", flush=True)
                        ready = True
                elif ready:
                    failures += 1
                    if failures >= 3:
                        raise RuntimeError("Game heartbeat failed")
                elif time.monotonic() - started > 120:
                    raise RuntimeError("Game startup timed out")
                next_probe = time.monotonic() + (12 if ready else 4)
            status("active" if ready else "starting")
            pause(3)
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=14)
            except subprocess.TimeoutExpired:
                # Exit container to reap any orphaned subprocesses.
                child.kill()
                child.wait()
                raise SystemExit(1)
        STAMP.unlink(missing_ok=True)
    if STOP:
        cur.execute("UPDATE stormcliff_world_lease SET planned=1, valid_until=UTC_TIMESTAMP(6) "
                    "WHERE id=1 AND owner=%s AND epoch=%s AND term=%s AND valid_until>UTC_TIMESTAMP(6)",
                    (NODE, epoch, term))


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


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        check()
    else:
        run()
