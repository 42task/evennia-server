"""Unity uses the same local speech worker as the glasses Portal."""
from collections import deque
import json
import os
import re
from time import monotonic

from django.utils.crypto import salted_hmac
from twisted.internet import threads

from mini.rooms import glasses_room
from server.conf.mini_portal import SPEECH_MANUAL, SPEECH_WORKERS, _prepare_speech

_pending = set()


def prepare(session, nonce, *, conversation=None):
    if not isinstance(nonce, str) or not re.fullmatch("[0-9a-f]{32}", nonce):
        return
    actor = session.get_puppet()
    account = session.account
    if not actor or not account or actor.account != account:
        return

    def reply(**fields):
        session.data_out(coast_speech=json.dumps(dict(request=nonce, **fields)))

    if os.environ.get("STORM_SPEECH") != "1":
        return reply(error="unconfigured")
    owner = account.pk
    now = monotonic()
    recent = vars(session).setdefault("_speech_turns", deque())
    while recent and recent[0] <= now - 30:
        recent.popleft()
    if len(recent) >= 12 or owner in _pending or len(_pending) >= SPEECH_WORKERS:
        return reply(error="rate")
    recent.append(now)
    location = actor.location
    # Menus and drafts need a transcript only. Older clients omit the flag.
    if conversation is False:
        mode, actions = "control", []
    else:
        mode = "unity_chat" if conversation is True else "unity"
        actions = [a for a in glasses_room(actor)["actions"] if a not in SPEECH_MANUAL]
    subject = salted_hmac("storm.unity.speech", str(owner), algorithm="sha256").hexdigest()

    def done(token):
        _pending.discard(owner)
        if (not session.logged_in or session.account != account or session.get_puppet() != actor
                or actor.account != account or actor.location != location):
            return
        if isinstance(token, str) and re.fullmatch("[a-f0-9]{64}", token):
            reply(token=token)
        else:
            reply(error="rate" if token == 429 else "unavailable")

    _pending.add(owner)
    # Only anonymous quota identity and the server's action list leave the reactor.
    threads.deferToThread(_prepare_speech, subject, mode, actions).addBoth(done)
