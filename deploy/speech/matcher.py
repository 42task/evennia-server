"""Private, message-framed links between the RTC worker and Evennia.

Only the supervisor holds the shared DeepSeek key. Each active turn borrows
one link exclusively. No listening port, pickle, audio or login credentials.
"""
from contextlib import contextmanager
import json
from multiprocessing import Pipe
from multiprocessing.connection import Connection
import os
from queue import Empty, SimpleQueue
from threading import Thread

from speech import text


_links = SimpleQueue()
_WAIT_SECONDS = 6


def _serve(link):
    with link:
        while True:
            try:
                transcript, actions, storytelling, conversation = json.loads(link.recv_bytes(32768))
                if (not isinstance(storytelling, bool) or not isinstance(conversation, bool)
                        or (conversation and not storytelling)
                        or not isinstance(actions, list) or len(actions) > 64
                        or not all(isinstance(a, str) and len(a) <= 80 for a in actions)):
                    return
                command = text.classify(transcript, actions, storytelling=storytelling, conversation=conversation)
                link.send_bytes(command.encode("utf-8"))
            except (EOFError, OSError, ValueError, TypeError, RecursionError):
                return


@contextmanager
def channels():
    """Pass only the client ends to the child. EOF retires old workers on restart."""
    clients = []
    try:
        for _ in range(2):  # Same concurrency as server.Grants.
            parent, child = Pipe()
            clients.append(child)
            Thread(target=_serve, args=(parent,), daemon=True).start()
        yield tuple(c.fileno() for c in clients)
    finally:
        for client in clients:
            client.close()


def connect():
    for fd in os.environ.pop("SPEECH_MATCH_FDS", "").split():
        os.set_inheritable(int(fd), False)
        _links.put(Connection(int(fd)))


def _discard_late_reply(link):
    # Keep the link out of circulation until this turn's response is gone.
    try:
        link.recv_bytes(256)
    except (OSError, EOFError):
        link.close()
    else:
        _links.put(link)


def classify(transcript, actions, *, storytelling=False, conversation=False):
    def local():
        # The RTC environment has no model key. Direct rules remain available.
        return text.classify(transcript, actions, allow_model=False,
                             storytelling=storytelling, conversation=conversation)

    try:
        link = _links.get_nowait()
    except Empty:
        return local()
    try:
        data = json.dumps([transcript, actions, storytelling, conversation], ensure_ascii=False).encode()
        link.send_bytes(data)
        if not link.poll(_WAIT_SECONDS):
            Thread(target=_discard_late_reply, args=(link,), daemon=True).start()
            return local()
        result = link.recv_bytes(256).decode()
    except (OSError, EOFError, ValueError):
        link.close()
        return local()
    _links.put(link)
    return result
