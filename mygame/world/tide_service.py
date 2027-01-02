"""Private journal and short-lived offers for the spoken half-chart story."""

from time import monotonic

from world import tide_chart as chart

_ROOMS = {9: "风暴海崖", 14: "临河客栈外", 17: "临河客栈"}
_OFFER = {
    "show": ("copy", chart.RUBBING, "井沿拓印", "照描井纹"),
    "tell": ("learn", chart.WARNING, "口诀", "记下口诀"),
}
_TTL = 120


def _room(caller):
    from world.lines import place

    where = place(caller.location)
    return _ROOMS.get(where.number) if where else None


def active(caller):
    return caller.db.tide_chart_active is True


def read_marks(caller):
    marks = caller.db.tide_chart_marks
    return marks if chart.validate(marks) else 0


def _tell(caller, text, *, share=False, hint=False):
    options = {"tide_voice": "share" if share else True}
    if hint:
        # Older AR builds already add a local hint to the observation.
        options["tide_hint"] = True
    caller.msg(text, options=options)


def observed(caller, verb):
    """Called only by the actual look/read handlers after success."""
    room = _room(caller)
    if not room or not caller.has_account or not active(caller):
        return
    before = read_marks(caller)
    marks, tip = chart.observe(before, room, verb)
    if marks != before:
        caller.db.tide_chart_marks = marks
    if tip:
        if verb == "看 店主":
            if caller.ndb.tide_shop_hint:
                return
            caller.ndb.tide_shop_hint = True
        caller.ndb.tide_last_line = tip
        _tell(caller, tip, hint=True)


def _peers(caller):
    room = caller.location
    if room and _room(caller):
        for peer in room.filter_visible(room.contents_get(exclude=caller), caller):
            if ("character" in peer._content_types and peer.has_account and peer.is_connected
                    and peer.account != caller.account and not peer.account.db_is_bot):
                yield peer


def _pending(caller, intent):
    offers = caller.ndb.tide_offers
    if not offers or intent not in offers:
        return False
    sender, room_id, visit, until, flag = offers[intent]
    if (monotonic() < until and caller.location and caller.location.pk == room_id
            and any(peer.pk == sender and peer.ndb.tide_visit == visit and active(peer)
                    and read_marks(peer) & flag for peer in _peers(caller))):
        return True
    offers.pop(intent, None)
    return False


def leave(caller):
    # Invoked when leaving the actual room, changing lines or logging out.
    caller.ndb.tide_offers = None
    caller.ndb.tide_visit = (caller.ndb.tide_visit or 0) + 1


def _share(caller, marks, action, target):
    intent, flag, title, accept = _OFFER[action]
    if not marks & flag:
        return _tell(caller, f"你还没有{title}。说「听海图」回想线索。")
    peers = [peer for peer in _peers(caller) if not target or peer.key.casefold() == target.casefold()]
    if target and len(peers) > 1:
        return _tell(caller, "这里有重名的旅人，无法确定你想分享给谁。")
    if not peers:
        return _tell(caller, "那位旅人不在这里。" if target else "这里没有其他旅人。")
    count = 0
    for peer in peers:
        if not active(peer):
            continue
        theirs = read_marks(peer)
        if theirs & flag or (intent == "learn" and theirs & chart.JOINED):
            continue
        offers = peer.ndb.tide_offers or {}
        if _pending(peer, intent):
            continue
        offers[intent] = (caller.pk, caller.location.pk, caller.ndb.tide_visit,
                          monotonic() + _TTL, flag)
        peer.ndb.tide_offers = offers
        _tell(peer, f"旅人{caller.key}想与你分享{title}。愿意的话，两分钟内说「{accept}」。"
              "离开这里就收不到了。", share=True)
        count += 1
    if count:
        return _tell(caller, f"你向{count}位旅人分享了{title}，由他们自己决定是否收下。")
    return _tell(caller, "这里暂时没有旅人能接收这条线索。")


def act(caller, intent, target=""):
    if intent == "replay":
        return _tell(caller, caller.ndb.tide_last_line or "这次连接还没听到海图线索。")
    if intent == "pause":
        if active(caller):
            caller.db.tide_chart_active = False
            leave(caller)
        return _tell(caller, "你放下了海图。线索都留着，想继续时说『听海图』。")
    room = _room(caller)
    if not room:
        return _tell(caller, "海图的线索在风暴海崖和临河客栈。到了那里，可以说「听海图」。")
    entering = not active(caller)
    if entering:
        if intent != "status":
            return _tell(caller, "半张海图是可选的故事。想参与时说「听海图」。")
        caller.db.tide_chart_active = True
    marks = read_marks(caller)
    if intent in _OFFER:
        return _share(caller, marks, intent, target)
    if intent in ("copy", "learn"):
        if not _pending(caller, intent):
            return _tell(caller, "这里没有待收的线索。请同地的旅人再展示一次。")
        caller.ndb.tide_offers.pop(intent)
    updated, line = chart.perform(marks, room, intent)
    if updated != marks:
        caller.db.tide_chart_marks = updated
    if entering:
        line += "\n想暂停，随时说「放下海图」。"
    caller.ndb.tide_last_line = line
    _tell(caller, line)


def add_voice_actions(caller, snapshot):
    """Only offer actions that work here. Existing exits retain their order."""
    room = _room(caller)
    if not room or snapshot.get("players") is None:
        return
    actions = snapshot["actions"]
    actions.append("听海图")
    if not active(caller):
        return
    actions.append("放下海图")
    marks = read_marks(caller)
    if room == _ROOMS[9] and marks & chart.WELL and not marks & chart.RUBBING:
        actions.append("拓印井沿")
    if marks & chart.SIGN and not marks & chart.WARNING:
        actions.append("辨认刻痕")
    if room == _ROOMS[17]:
        if marks & chart.LEDGER:
            actions.append("问掌柜海图")
        actions.append("问侍者")
    if marks & chart.RUBBING and marks & chart.FRAGMENT and not marks & chart.JOINED:
        actions.extend(("拼合海图", "铁链朝上", "铁链朝右", "铁链朝下", "铁链朝左"))
    if marks & chart.REVEALED and not marks & (chart.SECRET | chart.CREDIT):
        actions.extend(("替她保密", "记下绘图人"))
    if snapshot["players"]:
        for action, (intent, flag, _, accept) in _OFFER.items():
            if marks & flag:
                actions.append("展示拓印" if action == "show" else "展示口诀")
            elif _pending(caller, intent) and not (intent == "learn" and marks & chart.JOINED):
                actions.append(accept)
