"""Per-account collection, awarded only on entry into a real epilogue.

The character's tutorial tags and health are per journey. The account stores
only ordered counts; text, artwork IDs and eligibility all come from the server.
"""

CARDS = {
    "escape": ("携宝归航", False, "你携剑远航，古堡又亮起一盏孤灯。"),
    "victor": ("破雾剑士", True, "剑光穿透重甲，幽灵化作漫天星火。"),
    "freed": ("守夜人的黎明", True, "你接过誓言，守夜人终于看见日出。"),
    "farewell": ("风雨折返", False, "你在风雨中折返，古堡仍隐在雾里。"),
}
WATCH = "接替守夜"
VICTORY_TAG = "storm_guardian_defeated"


# Global passage and epilogue rooms have canonical aliases but no line.
# Keep them out of the regional population and routing logic.
_SHARED = {"leaving tutorial": 5, "tut#16": 64, "tut#05": 21, "tut#06": 23,
           "tut#07": 24, "tut#08": 27}


def _room_number(room):
    from world.lines import place

    if not room or "room" not in room._content_types:
        return None
    if where := place(room):
        return where.number
    return next((_SHARED[a.lower()] for a in room.aliases.all() if a.lower() in _SHARED), None)


def _in_adventure(character, location):
    number = _room_number(location)
    return number is not None and number not in (5, 64) and character.db.health_max is not None


def mark_victory(attacker, room):
    """Only the killer and online party members present for the kill qualify."""
    from world.parties import party_id

    if not room or attacker.location != room or not attacker.has_account:
        return
    party = party_id(attacker)
    for player in room.contents_get(content_type="character"):
        if player.has_account and player.is_connected and (
            player == attacker or (party and party_id(player) == party)
        ):
            player.tags.add(VICTORY_TAG, category="tutorial_world")


def watch_exit(character):
    """Use the same tomb, personal unlock and exit locks as normal completion."""
    from world.lines import place

    room = character.location
    where = place(room)
    if (not where or where.number != 61
            or not character.tags.has("rack_sarcophagus", category="tutorial_world")
            or character.tags.has(VICTORY_TAG, category="tutorial_world")):
        return None
    return next((door for door in room.exits if door.key == "结束旅程"
                 and door.destination and door.access(character, "view")
                 and door.access(character, "traverse")), None)


def _counts(account):
    saved = account.db.storm_ending_cards or {}
    return {key: count for key, count in saved.items()
            if key in CARDS and type(count) is int and count > 0}


def add_to_snapshot(character, snapshot):
    """Only called for the owning authenticated WebSocket, never for peers."""
    cards = []
    for key, count in _counts(character.account).items():
        title, good, description = CARDS[key]
        cards.append(dict(id=key, title=title, good=good, description=description, count=count))
    snapshot["endingCards"] = cards
    snapshot["endingTotal"] = sum(card["count"] for card in cards)
    snapshot["canGiveUp"] = _in_adventure(character, character.location)
    if "结束旅程" in snapshot["actions"] and watch_exit(character):
        snapshot["actions"].append(WATCH)


def award(character, source, destination, move_type):
    """Called before OutroRoom clears health and the per-journey unlocks.

    Re-login, line transfers, leaving the intro and re-entering an epilogue
    are not completions. Existing in-progress saves use the same unlocks.
    """
    start, end = _room_number(source), _room_number(destination)
    if not start or not end:
        return
    if end == 5 and move_type == "give_up" and _in_adventure(character, source):
        key = "farewell"
    elif (start == 61 and end == 64 and move_type in ("traverse", "stand_watch")
          and character.tags.has("rack_sarcophagus", category="tutorial_world")):
        if character.tags.has(VICTORY_TAG, category="tutorial_world"):
            key = "victor"
        else:
            key = "freed" if move_type == "stand_watch" else "escape"
    else:
        return
    counts = _counts(character.account)
    count = counts.pop(key, 0) + 1
    character.account.db.storm_ending_cards = {key: count, **counts}
    title, _, description = CARDS[key]
    character.msg(f"结局「{title}」　{description}")
