"""Non-blocking admission for a single container, independent of the DB lease."""
import os
from pathlib import Path

PATH = Path("/tmp/world_activity.lock")


def acquire(*, writer=False):
    import fcntl

    fd = os.open(PATH, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    handle = os.fdopen(fd, "wb")
    try:
        fcntl.flock(fd, (fcntl.LOCK_EX if writer else fcntl.LOCK_SH) | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    except BaseException:
        handle.close()
        raise
    return handle


def exclusive():
    """Only the elected supervisor can request this when the world is idle."""
    return acquire(writer=True)


def join():
    """Hold the returned handle until all callbacks finish. Never block the reactor."""
    if not os.environ.get("WORLD_NODE"):
        from io import BytesIO
        return BytesIO()
    return acquire()
