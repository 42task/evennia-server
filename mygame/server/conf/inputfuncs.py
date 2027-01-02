"""
Input functions

Input functions are always called from the client (they handle server
input, hence the name).

This module is loaded by being included in the
`settings.INPUT_FUNC_MODULES` tuple.

All *global functions* included in this module are considered
input-handler functions and can be called by the client to handle
input.

An input function must have the following call signature:

    cmdname(session, *args, **kwargs)

Where session will be the active session and *args, **kwargs are extra
incoming arguments and keyword properties.

A special command is the "default" command, which is will be called
when no other cmdname matches. It also receives the non-found cmdname
as argument.

    default(session, cmdname, *args, **kwargs)

"""

# def oob_echo(session, *args, **kwargs):
#     """
#     Example echo function. Echoes args, kwargs sent to it.
#
#     Args:
#         session (Session): The Session to receive the echo.
#         args (list of str): Echo text.
#         kwargs (dict of str, optional): Keyed echo text
#
#     """
#     session.msg(oob=("echo", args, kwargs))
#
#
# def default(session, cmdname, *args, **kwargs):
#     """
#     Handles commands without a matching inputhandler func.
#
#     Args:
#         session (Session): The active Session.
#         cmdname (str): The (unmatched) command name
#         args, kwargs (any): Arguments to function.
#
#     """
#     pass


def coast_lobby(session, *args, **kwargs):
    """Stage one valid candidate on this connection without looking up a player."""
    if (session.protocol_key != "websocket" or session.logged_in or session.account
            or session.lobby_profile is not None or len(args) != 1 or kwargs):
        return
    from mini.travelers import lobby_profile

    session.lobby_profile = lobby_profile(args[0])


def coast_outfit(session, *args, **kwargs):
    """Only the active character can change clothes. The next room poll confirms the result."""
    if (session.protocol_key != "websocket" or not session.logged_in or not session.account
            or len(args) != 1 or kwargs):
        return
    viewer = session.get_puppet()
    if viewer is None or viewer.account != session.account:
        return
    from mini.accounts import change_outfit

    change_outfit(session.account, viewer, args[0])


def coast_room(session, *args, **kwargs):
    """Optional read-only snapshot for a logged-in WebSocket player."""
    if session.protocol_key != "websocket" or not session.logged_in:
        return
    # Re-negotiate per connection on every poll, including voice snapshots.
    # A previous puppet's opt-in must not survive an invalid request.
    session.coast_story_v = 0
    session.coast_links = False
    viewer = session.get_puppet()
    if viewer is None:
        return
    import json
    from mini.rooms import glasses_room
    from world.atlas import explored_rooms
    from world.coast_board import coast_board
    from world.endings import add_to_snapshot
    snapshot = glasses_room(viewer)
    if args != ("voice",) or not session.account or session.account != viewer.account:
        snapshot.pop("voiceRoom", None)
    snapshot["board"] = coast_board(viewer, snapshot)
    if session.account and session.account == viewer.account:
        if viewer.db.creator_id == session.account.pk:
            snapshot["canChangeOutfit"] = True
        # A capability of this authenticated connection, never a player setting.
        session.coast_links = kwargs.get("links") is True
        version = kwargs.get("story_v")
        if type(version) is int and version == 1:
            session.coast_story_v = 1
        add_to_snapshot(viewer, snapshot)
        from world.tide_service import active, read_marks

        snapshot["exploredRooms"] = explored_rooms(viewer)
        snapshot["tideChart"] = {"v": 1, "marks": read_marks(viewer), "active": active(viewer)}
    session.data_out(coast_room=json.dumps(snapshot, ensure_ascii=False, allow_nan=False))


def coast_ping(session, *args, **kwargs):
    """Acknowledge a browser heartbeat without executing a game command."""
    session.data_out(coast_pong="ok")


def coast_voice(session, *args, **kwargs):
    """Issue a private WHIP grant for the puppet's current visible room only."""
    if session.protocol_key != "websocket" or not session.logged_in or len(args) != 1:
        return
    import json
    import re
    import secrets
    from collections import deque
    from time import monotonic
    from mini.rooms import glasses_room
    from server.conf.room_voice import MAX_UID, issue_voice, valid_channel

    if not isinstance(args[0], str):
        return
    channel, _, nonce = args[0].partition(":")
    if not valid_channel(channel) or not re.fullmatch("[0-9a-f]{32}", nonce):
        return
    viewer = session.get_puppet()
    if viewer is None or not session.account or viewer.account != session.account:
        return

    def reply(**data):
        session.data_out(coast_voice=json.dumps(dict(request=nonce, **data)))

    now = monotonic()
    recent = vars(session).setdefault("_coast_grants", deque())
    while recent and recent[0] <= now - 30:
        recent.popleft()
    if len(recent) >= 12:
        return reply(error="rate")
    recent.append(now)
    room = glasses_room(viewer)
    if room["voiceRoom"] != channel or not isinstance(room["players"], list):
        return reply(error="room")
    if "_coast_uid" not in vars(session):
        session._coast_uid = secrets.randbelow(MAX_UID) + 1
    grant = issue_voice(channel, session._coast_uid)
    if not grant:
        return reply(error="unconfigured")
    reply(**grant)


def coast_speech(session, *args, **kwargs):
    """Request a single private turn. Unity confirms actions through normal text input."""
    if session.protocol_key != "websocket" or not session.logged_in or len(args) != 1:
        return
    if kwargs and (kwargs.keys() != {"conversation"} or type(kwargs["conversation"]) is not bool):
        return
    from server.conf.websocket_speech import prepare

    prepare(session, args[0], **kwargs)
