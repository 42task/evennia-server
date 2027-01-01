"""Optional presentation metadata for a single, already addressed Evennia line.

The source is supplied by game code, never by the text being displayed. The
session consumes it after localization and after choosing the MXP rendition.
Nothing here looks up world state, delivers another message or executes a verb.
"""

import re
from contextlib import contextmanager
from contextvars import ContextVar

from evennia.utils.ansi import parse_ansi


_LINK = re.compile(r"\|lc([^|]+)\|lt\[\1\]\|le")
_combat = ContextVar("coast_combat", default=None)


@contextmanager
def combat_lines(mob):
    """Tag only the built-in Mob.at_hit emissions, without copying combat logic."""
    token = _combat.set({
        mob.db.weapon_ineffective_msg: dict(kind="result", event="damage"),
        mob.db.hit_msg: dict(kind="result", event="ghost_hit", audience="room"),
        mob.db.death_msg: dict(kind="result", event="ghost_defeated", outcome="success"),
    })
    try:
        yield
    finally:
        _combat.reset(token)


def player_source(mode, name):
    """Use the display name for this recipient, never a dbref or account id."""
    source = {"speaker": name, "role": "player", "delivery": mode}
    if mode in ("say", "whisper", "channel", "page"):
        audience = {"say": "room", "channel": "channel"}.get(mode, "private")
        return dict(source, kind="chat", audience=audience)
    return dict(source, kind="action", audience="room", event=mode)


def _default_source(text, meta):
    mode = meta.get("type")
    if "from_channel" in meta:
        mode = "channel"
    if mode in ("say", "whisper", "channel", "page", "pose", "traverse", "move"):
        return player_source(mode, None)
    if mode == "look":
        return {"kind": "narration", "event": "look"}
    combat = _combat.get()
    if not meta and combat and text in combat:
        return combat[text]
    # Menus, help, inventory and unclassified notifications are not dialogue.
    return {"kind": "system"}


def _segments(text, story, allowed):
    """Locate links in the marked source, never by searching for literal [words]."""
    speech = story.get("speech")
    if not (speech or allowed) or len(text) > 4096:
        return
    # Capture positions before stripping MXP. An identical label earlier in
    # this sentence is just prose. Keep the original order of marked commands.
    def plain(value):
        return parse_ansi(value, strip_ansi=True, mxp=False)

    pieces, links = [], {}
    offset = cursor = 0
    if allowed:
        for match in _LINK.finditer(text):
            command = match[1]
            if command not in allowed:
                continue
            prefix, label = plain(text[cursor:match.start()]), f"[{command}]"
            pieces.extend((prefix, label))
            offset += len(prefix)
            links[offset] = command
            offset += len(label)
            cursor = match.end()
            if speech:
                speech = speech.replace(f"「{command}」", label)
    pieces.append(plain(text[cursor:]))
    body = "".join(pieces)
    story["commands"] = list(links.values())
    story["actionable"] = bool(links)
    # Speech is the quote after the attribution, even if it repeats the name.
    start = body.rfind(speech) if speech else -1
    stop = start + len(speech) if start >= 0 else -1
    cuts = {0, len(body)}
    if start >= 0:
        cuts.update((start, stop))
    for pos, command in links.items():
        cuts.update((pos, pos + len(command) + 2))
    runs = []
    boundaries = sorted(cuts)
    for left, right in zip(boundaries, boundaries[1:]):
        fragment = body[left:right]
        if left in links:
            runs.append({"type": "command", "text": fragment, "command": links[left]})
            continue
        if start <= left < stop:
            kind = "speech"
        elif story["isNarration"] or (right == start and story.get("event") in ("map", "murmur", "refuse")):
            kind = "narration"
        else:
            kind = "text"
        runs.append({"type": kind, "text": fragment})
    if runs:
        story["segments"] = runs


def annotate(value, source=None):
    """Preserve the old argument and kwargs verbatim, including missing type."""
    if isinstance(value, str):
        text, meta = value, {}
    elif (isinstance(value, (tuple, list)) and len(value) == 2
          and isinstance(value[0], str) and isinstance(value[1], dict)):
        text, meta = value
    else:
        return value
    if not text or "story" in meta:
        return value
    if not source:
        source = _default_source(text, meta)
    kind = source["kind"]
    role = source.get("role", "system" if kind == "system" else "narrator")
    commands = source.get("commands", []) if role != "player" and kind != "chat" else []
    story = {
        "version": 1, "kind": kind, "role": role,
        "audience": source.get("audience", "private"),
        "isNarration": kind in ("narration", "environment", "result", "hint"),
        "actionable": False, "commands": [],
    }
    for key in ("speaker", "name", "delivery", "event", "speech", "emotion", "animation", "outcome"):
        if source.get(key):
            story[key] = source[key]
    # An optional response from the listener, separate from the NPC's
    # animation. Neither quoted words nor the player's input can select it.
    if kind == "dialogue" and role == "npc" and story["audience"] == "private" and story.get("speech"):
        reaction = {
            ("innkeeper", "talking"): "nod",
            ("innkeeper", "map"): "puzzled",
            ("ghost", "spirit"): "shake_head",
            ("ghost", "murmur"): "puzzled",
        }.get((story.get("speaker"), story.get("event")))
        if reaction:
            story["reaction"] = reaction
    _segments(text, story, commands)
    return text, {**meta, "story": story}
