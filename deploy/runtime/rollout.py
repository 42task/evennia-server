"""Advertise a tested standby and request one idle handoff to its direct successor.

The lease supervisor is the only writer of these two rows. The standby never runs
Django or a second copy of the game. A failure here must not evict the leader.
"""
import json
import os
from pathlib import Path
import re
import socket
import time

VERSION = Path("/opt/evennia/deploy/webproxy/version.json")
BASE = Path("/opt/evennia/deploy/runtime/previous")
REPORT = Path("/tmp/world_release.json")
REVISION = re.compile("[0-9a-f]{40}")
TABLE = """
CREATE TABLE IF NOT EXISTS stormcliff_rollout (
    node CHAR(2) PRIMARY KEY,
    revision CHAR(40) NOT NULL,
    predecessor CHAR(40) NOT NULL,
    target_epoch BIGINT UNSIGNED NOT NULL,
    first_seen DATETIME(6) NOT NULL,
    steady_since DATETIME(6) NOT NULL,
    last_seen DATETIME(6) NOT NULL,
    ready BOOLEAN NOT NULL
) ENGINE=InnoDB
"""
_initialized = False


def revision():
    commit = json.loads(VERSION.read_text())["gitCommit"]
    if not REVISION.fullmatch(commit):
        raise ValueError("Invalid release")
    return commit


def speech_configured():
    if os.environ.get("STORM_SPEECH") != "1":
        return False
    # Mirror the speech worker's offline configuration check. Do not import
    # the SDK into the supervisor or start RTC for a standby.
    import sys
    deploy = str(Path(__file__).resolve().parent.parent)
    if deploy not in sys.path:
        sys.path.append(deploy)
    from speech.provider import configured
    return configured(os.environ)


def speech_ready():
    if not speech_configured():
        return False
    try:
        for port in (4175, 4177):
            with socket.create_connection(("127.0.0.1", port), timeout=.2):
                pass
        return True
    except OSError:
        return False


def advertise(cur, node):
    global _initialized
    if not _initialized:
        cur.execute(TABLE)
        _initialized = True
    commit = revision()
    base = BASE.read_text().strip()
    if not REVISION.fullmatch(base):
        raise ValueError("Missing release predecessor")
    # Bind a new revision to the observed owner's term. A restart, timeout or
    # failed activation must not re-arm the same image against a later term.
    cur.execute("""
        SELECT epoch FROM stormcliff_world_lease WHERE id=1 AND owner<>%s
          AND valid_until>UTC_TIMESTAMP(6)
    """, (node,))
    row = cur.fetchone()
    if row is None:
        return
    ready = int(speech_configured())
    cur.execute("""
        INSERT INTO stormcliff_rollout
          (node,revision,predecessor,target_epoch,first_seen,steady_since,last_seen,ready)
          VALUES (%s,%s,%s,%s,UTC_TIMESTAMP(6),UTC_TIMESTAMP(6),UTC_TIMESTAMP(6),%s)
        ON DUPLICATE KEY UPDATE
          steady_since=IF(revision<>%s OR ready=0 OR last_seen<UTC_TIMESTAMP(6)-INTERVAL 7 SECOND,
                          UTC_TIMESTAMP(6),steady_since),
          first_seen=IF(revision<>%s,UTC_TIMESTAMP(6),first_seen),
          target_epoch=IF(revision<>%s,%s,target_epoch),
          predecessor=%s,revision=%s,last_seen=UTC_TIMESTAMP(6),ready=%s
    """, (node, commit, base, row[0], ready, commit, commit, commit, row[0], base, commit, ready))


def request(cur, node, epoch):
    """Return True only for a fresh, stable peer with our exact predecessor."""
    peer = "g1" if node == "g0" else "g0"
    commit = revision()
    cur.execute("""
        SELECT revision, predecessor, target_epoch,
               TIMESTAMPDIFF(SECOND,first_seen,UTC_TIMESTAMP(6)) FROM stormcliff_rollout
         WHERE node=%s AND ready=1 AND last_seen>UTC_TIMESTAMP(6)-INTERVAL 6 SECOND
           AND last_seen>=steady_since+INTERVAL 8 SECOND
    """, (peer,))
    row = cur.fetchone()
    if not row or not REVISION.fullmatch(row[0]):
        REPORT.unlink(missing_ok=True)
        return False
    live = speech_ready()
    report = dict(gitCommit=commit, rollout=1, node=node, epoch=epoch, updated=int(time.time()),
                  speech=live, peer=peer, peerCommit=row[0])
    scratch = REPORT.with_suffix(".new")
    scratch.write_text(json.dumps(report))
    scratch.replace(REPORT)
    return live and row[0] != commit and row[1] == commit and row[2] == epoch and 8 <= row[3] < 600
