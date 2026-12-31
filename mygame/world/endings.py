"""Per-account collection, awarded only on entry into a real epilogue.

The account's ordered collection retains historical counts. A character's
current ending is separate and lasts only for the visit that earned it.
"""

CARDS = {
    "escape": ("携宝归航", False, "你携剑远航，古堡又亮起一盏孤灯。"),
    "victor": ("破雾剑士", True, "剑光穿透重甲，幽灵化作漫天星火。"),
    "freed": ("守夜人的黎明", True, "你接过誓言，守夜人终于看见日出。"),
    "farewell": ("风雨折返", False, "你在风雨中折返，古堡仍隐在雾里。"),
}
WATCH = "接替守夜"
VICTORY_TAG = "storm_guardian_defeated"


def _in_adventure(character, location):
    from world.lines import place

    where = place(location)
    return bool(where and where.region != "foyer" and character.db.health_max is not None)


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
    """Only called for the owning authenticated session, never for peers."""
    cards = []
    counts = _counts(character.account)
    for key, count in counts.items():
        title, good, description = CARDS[key]
        cards.append(dict(id=key, title=title, good=good, description=description, count=count))
    snapshot["endingCards"] = cards
    snapshot["endingTotal"] = sum(card["count"] for card in cards)
    visit = character.ndb.storm_ending_visit
    if visit:
        room, key, is_new = visit
        if character.location == room and key in counts:
            snapshot["endingVisit"] = {"id": key, "new": is_new}
    snapshot["canGiveUp"] = _in_adventure(character, character.location)
    if "结束旅程" in snapshot["actions"] and watch_exit(character):
        snapshot["actions"].append(WATCH)


def award(character, source, destination, move_type):
    """Called before OutroRoom clears health and the per-journey unlocks.

    Re-login, line transfers, leaving the intro and re-entering an epilogue
    are not completions. Existing in-progress saves use the same unlocks.
    """
    from world.lines import place

    character.ndb.storm_ending_visit = None
    start, end = place(source), place(destination)
    if not start or not end:
        return
    if end.number == 5 and move_type == "give_up" and _in_adventure(character, source):
        key = "farewell"
    elif (start.number == 61 and end.number == 64 and move_type in ("traverse", "stand_watch")
          and character.tags.has("rack_sarcophagus", category="tutorial_world")):
        if character.tags.has(VICTORY_TAG, category="tutorial_world"):
            key = "victor"
        else:
            key = "freed" if move_type == "stand_watch" else "escape"
    else:
        return
    counts = _counts(character.account)
    is_new = key not in counts
    if is_new:
        character.account.db.storm_ending_cards = {key: 1, **counts}
    # Replaying a known ending still runs its scene, without writing the album.
    character.ndb.storm_ending_visit = (destination, key, is_new)
    title, _, description = CARDS[key]
    character.msg(f"结局「{title}」　{description}", coast_story=dict(kind="result", event="ending"))
