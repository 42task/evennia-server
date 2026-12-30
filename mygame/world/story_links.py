"""Explicit, private instructions for the tabletop client.

    send_hint(character, "试试 |w看 古井|n。", "看 古井")

Only list literal commands authored for this line. Never pass chat, player
names, or generated dialogue as commands. The label and the command always
match. Ordinary brackets and other highlighted words have no special meaning.
"""

import re


def _linked(text, commands):
    for command in commands:
        # Evennia's MXP labels and its WebSocket command strings must each
        # fit on one line and contain no markup or quoting characters.
        if not re.fullmatch(r"[\w 。，？！、·-]{1,120}", command) or not command.strip():
            continue
        for label in (f"|w{command}|n", f"「{command}」"):
            before, found, after = text.rpartition(label)
            if found:
                # A hint may first name the object, then suggest the action.
                text = f"{before}|w|lc{command}|lt[{command}]|le|n{after}"
                break
    return text


def send_hint(character, text, *commands, coast_story=None):
    """Only opt-in WebSocket sessions see links, even for a shared character."""
    source = coast_story or {"kind": "hint"}
    if not commands:
        return character.msg(text, coast_story=source)
    linked, plain = [], []
    for session in character.sessions.all():
        flags = session.protocol_flags or {}
        if (session.protocol_key == "websocket" and session.logged_in
                and getattr(session, "coast_links", False) is True
                and not (flags.get("RAW") or flags.get("SCREENREADER"))):
            linked.append(session)
        else:
            plain.append(session)
    if not linked:
        return character.msg(text, coast_story=source)
    marked = _linked(text, commands)
    character.msg(marked, session=linked, coast_story={**source, "commands": commands})
    if plain:
        character.msg(text, session=plain, coast_story=source)
