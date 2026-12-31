"""A party survives logout. Invitations are short-lived and require explicit consent."""

from time import monotonic
from uuid import uuid4

from django.conf import settings
from django.db import transaction
from evennia.utils.search import search_object_attribute

from mini.travelers import COLORS


_PARTY = "storm_party"
INVITE_SECONDS = 60


def capacity():
    return min(5, getattr(settings, "STORM_LINE_CAPACITY", 30))


def party_id(character):
    return character.attributes.get(_PARTY, strattr=True)


def color(key):
    """Keep the same uniform across logins and leader changes."""
    return COLORS[int(key, 16) % len(COLORS)] if key else None


def members(character):
    """One membership attribute per character. Earliest remaining join is leader."""
    key = party_id(character)
    if not key:
        return []
    roster = search_object_attribute(key=_PARTY, strvalue=key)
    return list(roster.order_by("db_attributes__id"))


def _join(character, key):
    character.ndb.storm_invitation = None
    character.attributes.add(_PARTY, key, strattr=True)


def create(character):
    if not party_id(character):
        room = character.location
        visible = room.filter_visible(room.contents_get(exclude=character), character) if room else ()
        used = {color(party_id(obj)) for obj in visible if "character" in obj._content_types}
        for _ in range(32):
            key = uuid4().hex
            if color(key) not in used:
                break
        _join(character, key)
        character.msg(f"已创建队伍。队色为{color(key)}。输入「邀请 角色名」邀请在线旅人。")


def _invitation(character):
    invitation = character.ndb.storm_invitation
    if invitation:
        leader, key, expires = invitation
        if leader.pk and monotonic() < expires and party_id(leader) == key:
            return invitation
        character.ndb.storm_invitation = None


def invite(leader, target):
    roster = members(leader)
    if leader == target:
        leader.msg("不能邀请自己。")
    elif roster and roster[0] != leader:
        leader.msg("只有队长可以邀请队员。")
    elif max(1, len(roster)) >= capacity():
        leader.msg("队伍已满。")
    elif party_id(target):
        leader.msg("对方已经有队伍了。")
    elif _invitation(target):
        leader.msg("对方有一份待处理的邀请，请稍后再试。")
    else:
        create(leader)
        target.ndb.storm_invitation = (leader, party_id(leader), monotonic() + INVITE_SECONDS)
        target.msg(
            f"{leader.get_display_name(target)}邀请你加入队伍。"
            f"请在 {INVITE_SECONDS} 秒内输入「接受邀请」或「拒绝邀请」。"
        )
        leader.msg(f"已向{target.get_display_name(leader)}发出组队邀请。")


def reply(character, accept):
    invitation = _invitation(character)
    if not invitation:
        character.msg("没有有效的组队邀请。")
        return
    leader, key, _ = invitation
    character.ndb.storm_invitation = None
    if not accept:
        character.msg("已拒绝组队邀请。")
        leader.msg(f"{character.get_display_name(leader)}拒绝了组队邀请。")
        return
    roster = members(leader)
    if party_id(character) or not roster or roster[0] != leader:
        character.msg("队伍已经变化，请重新邀请。")
    elif len(roster) >= capacity():
        character.msg("队伍已满。")
    else:
        _join(character, key)
        for member in [*roster, character]:
            member.msg(f"{character.get_display_name(member)}加入了队伍。")


def leave(character, disband=False):
    from world.lines import leave_instance, release_party

    roster = members(character)
    if not roster:
        character.msg("你还没有队伍。")
        return True
    if disband and roster[0] != character:
        character.msg("只有队长可以解散队伍。")
        return False
    key = party_id(character)
    leaving = roster if disband else [character]
    # Move even offline members' return locations before revoking instance access.
    if not all(leave_instance(member) for member in leaving):
        character.msg("暂时无法退出古堡，队伍关系已保留。请稍后再试。")
        return False
    with transaction.atomic():
        for member in leaving:
            member.attributes.remove(_PARTY)
    if len(leaving) == len(roster):
        release_party(key)
    for member in leaving:
        member.msg("队伍已解散。" if disband else "你已离开队伍。")
    if not disband:
        for member in roster:
            if member != character:
                message = f"{character.get_display_name(member)}离开了队伍。"
                if roster[0] == character:
                    message += f"{roster[1].get_display_name(member)}接任队长。"
                member.msg(message)
    return True
