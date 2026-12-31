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
    snapshot.pop("voiceRoom", None)
    snapshot["board"] = coast_board(viewer, snapshot)
    if session.account and session.account == viewer.account:
        # A capability of this authenticated connection, never a player setting.
        session.coast_links = kwargs.get("links") is True
        version = kwargs.get("story_v")
        if type(version) is int and version == 1:
            session.coast_story_v = 1
        add_to_snapshot(viewer, snapshot)
        snapshot["exploredRooms"] = explored_rooms(viewer)
    session.data_out(coast_room=json.dumps(snapshot, ensure_ascii=False, allow_nan=False))


def coast_ping(session, *args, **kwargs):
    """Acknowledge a browser heartbeat without executing a game command."""
    session.data_out(coast_pong="ok")
