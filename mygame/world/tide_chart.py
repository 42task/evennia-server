"""The half chart as a spoken adventure. No client layout or session state.

Only the caller knows which observations succeeded and which private offers
were accepted. Keep this journal separate from the character's inventory.
"""

# The persistent values are shared with StormCoast's TideStory.Saved.
WELL = 1
SIGN = 2
LEDGER = 4
RUBBING = 8
FRAGMENT = 16
WARNING = 32
JOINED = 64
REVEALED = 128
SECRET = 256
CREDIT = 512
COPIED = 1024
TOLD = 2048

_SHORE = "风暴海崖"
_YARD = "临河客栈外"
_INN = "临河客栈"
_PIECES = RUBBING | FRAGMENT
_DECIDED = SECRET | CREDIT
_VERSE = "井水在下，铁链向水。"
_ROUTE = "井沿合成了一个圆。浪纹连成一条路，从风暴海崖通到临河客栈。路的尽头有个托盘，托盘下藏着一支笔。"
_DIRECTIONS = "可以说「铁链朝上」、「铁链朝右」、「铁链朝下」，或者「铁链朝左」。选一句就好，猜错也不会丢掉线索。"
_MISSES = {
    "up": "铁链悬向天，浪纹断成两截。试想一枚铜钱落进井里的方向。",
    "right": "铁链横穿了酒馆，井口还缺半圈。再转一转。",
    "left": "铁链拖进海里，浪纹却错开了。风暴也吹不动沉重的铁链。",
}


def validate(marks):
    """Accept exactly the journal states reachable from an empty journal."""
    if type(marks) is not int or not 0 <= marks < 4096:
        return False
    if marks & COPIED and not marks & RUBBING:
        return False
    if marks & TOLD and not marks & WARNING:
        return False
    if marks & RUBBING and not marks & (WELL | COPIED):
        return False
    if marks & WARNING and not marks & (SIGN | TOLD):
        return False
    if marks & FRAGMENT and not marks & LEDGER:
        return False
    if marks & JOINED and marks & _PIECES != _PIECES:
        return False
    if marks & REVEALED and not marks & JOINED:
        return False
    if marks & _DECIDED and not marks & REVEALED:
        return False
    return marks & _DECIDED != _DECIDED


def observe(marks, place, verb):
    """Record a successful server observation, never a request or a quote.

    店主 is scenery. Its one-off hint is deduplicated by the caller because
    the shared save format has no bit for it. It cannot unlock the ledger.
    """
    if not validate(marks):
        raise ValueError("Invalid tide chart journal")
    if place == _INN and verb == "看 店主" and not marks & LEDGER:
        return marks, "掌柜手边似乎压着什么。说「看掌柜」，听听他在忙什么。"
    if place == _SHORE and verb == "看 古井":
        flag = WELL
        tip = None if marks & RUBBING else "井沿的石缝里刻着细浪。说「拓印井沿」，把浪纹拓下来。想回顾线索，说「听海图」。"
    elif place == _SHORE and verb == "读 木牌":
        flag = SIGN
        tip = None if marks & WARNING else "木牌边缘还有几道刻痕。说「读刻痕」，辨认那行小字。"
    elif place == _INN and verb == "看 掌柜":
        flag = LEDGER
        tip = "账本里露出半张图。说「问掌柜海图」，听他讲讲来历。"
    else:
        return marks, None
    return marks | flag, None if marks & (flag | _DECIDED) else tip


def _to_inn(place):
    if place == _INN:
        return ""
    if place == _YARD:
        return "说「进店」，到临河客栈。"
    return "从风暴海崖到临河客栈，先说「爬树」，找到北边小路。再说「北」。到了店外，说「进店」。"


def _to_shore(place):
    if place == _SHORE:
        return ""
    if place == _INN:
        return "先说「出店」，再说「南」，回到风暴海崖。"
    if place == _YARD:
        return "说「南」，回到风暴海崖。"
    return "先到风暴海崖。"


def _next(marks, place):
    if marks & SECRET:
        return "你已经替她保密，海图上没有署名。想再见她，到客栈说「问侍者」。"
    if marks & CREDIT:
        return "你已经记下绘图人，阿澜。到客栈说「问侍者」，听听她怎么说。"
    if marks & REVEALED:
        return "阿澜把笔递给你。你可以说「替她保密」，也可以说「记下绘图人」。落笔后就不能再改了。"
    if marks & JOINED:
        return _to_inn(place) + "端酒的姑娘也拿着这样的托盘。说「问侍者」。"
    if marks & _PIECES == _PIECES:
        return "两张纸都齐了。说「拼海图」，试着合上井口。"
    if place == _INN and not marks & FRAGMENT:
        if marks & LEDGER:
            return "说「问掌柜海图」，打听账本里的那张图。"
        return "掌柜正在柜台前忙活。说「看掌柜」。"
    if not marks & RUBBING:
        if marks & WELL:
            return _to_shore(place) + "说「拓印井沿」，把浪纹拓下来。"
        return _to_shore(place) + "老水手说，海崖的古井里没有水，井沿上却有浪。说「看古井」。"
    action = "问掌柜海图" if marks & LEDGER else "看掌柜"
    return _to_inn(place) + f"见到掌柜，说「{action}」。"


def _status(marks, place):
    lines = ["半张海图。"]
    if marks & WELL:
        lines.append("古井塌了半边，井沿刻着浪纹，井里垂着铁链。")
    if marks & SIGN:
        lines.append("木牌警告吊桥年久失修。")
        if not marks & WARNING:
            lines.append("牌边还刻着小字。可以说「读刻痕」。")
    if marks & WARNING:
        source = "旅人的耳语" if marks & TOLD else "木牌的刻痕"
        lines.append(f"{source}里有句口诀。{_VERSE}")
    if marks & RUBBING:
        source = "旅人借你照描的" if marks & COPIED else "你做的"
        lines.append(f"{source}井沿拓印上，能辨出半圈石纹和一条悬空的铁链。")
    if marks & FRAGMENT:
        lines.append("半张旧海图标着风暴海崖和古井。纸从井口撕开，剩下半圈井沿。")
    elif marks & LEDGER:
        lines.append("掌柜的账本里夹着半张画着海崖的图。")
    if marks & JOINED:
        lines.append(_ROUTE)
    lines.append(_next(marks, place))
    return "\n".join(lines)


def _keeper(marks):
    if marks & SECRET:
        return "你问那张图？账本里从来没夹过什么。"
    if marks & CREDIT:
        return "阿澜。她的名字，我也替你记下了。"
    if marks & REVEALED:
        return "她总算肯把名字告诉你了。"
    if marks & JOINED:
        return "她端酒时用左手。右手？怕蹭掉指尖的墨。"
    if marks & FRAGMENT:
        if marks & RUBBING:
            return "试把井口合在一起。木牌背后刻着一句口诀。"
        return "你来得正好。海崖古井的井沿，还缺一张拓印。"
    if marks & RUBBING:
        return "这圈石纹我认得。拿去，替我找找画这张图的人。"
    return "半张图，押了三夜的房钱。你拿去，去海崖找另一半吧。"


def _maid(marks):
    if not marks & FRAGMENT:
        return "客官，茶刚沏好。"
    if not marks & JOINED:
        if marks & RUBBING:
            return "你手里的拓印和那张图，井沿恰好各占半圈。试着把它们拼起来吧。"
        return "这圈浪纹我见过。去风暴海崖看看古井，兴许能拓下另一半。"
    if marks & SECRET:
        return "嘘，还是叫我小二。你的茶，我留在老位子。"
    if marks & CREDIT:
        return "你把我的名字写在海图上了？那下一张，我亲自来画。"
    if marks & REVEALED:
        return "想好了吗？你的手记里，要不要留我的名字？"
    if marks & (COPIED | TOLD):
        return "两个人，竟把海路找回来了。我叫阿澜，图是我画的。"
    return "认出我的笔迹了？我是阿澜。那年风暴里，只有半张图上了岸。"


def perform(marks, place, intent):
    """Resolve one explicit action. The caller authenticates copy and learn."""
    if not validate(marks):
        raise ValueError("Invalid tide chart journal")
    if intent in ("status", "repeat"):
        return marks, _status(marks, place)
    if intent == "trace":
        if marks & RUBBING:
            return marks, "你已经有了井沿拓印。" + _next(marks, place)
        if not marks & WELL:
            return marks, _to_shore(place) + "先说「看古井」，再说「拓印井沿」。"
        if place != _SHORE:
            return marks, _to_shore(place) + "到了井边，再说「拓印井沿」。"
        marks |= RUBBING
        line = "你把纸按进石缝，拓下半圈井沿和一条铁链。井沿拓印边上有一滴酒渍。"
        if not marks & (SIGN | WARNING):
            line += "附近有块木牌。想多找条线索，可以说「读木牌」。"
    elif intent == "mark":
        if marks & WARNING:
            return marks, "你已经记住了口诀。" + _VERSE
        if not marks & SIGN:
            return marks, _to_shore(place) + "先说「读木牌」，再说「读刻痕」。"
        marks |= WARNING
        line = "你沿着木牌的刻痕，辨出两行小字。" + _VERSE
    elif intent == "keeper":
        if place != _INN:
            return marks, _to_inn(place) + "见到掌柜才能当面问这张图。"
        if not marks & LEDGER:
            return marks, "先说「看掌柜」，留意他手边的东西。"
        line = f"掌柜说：「{_keeper(marks)}」"
        if not marks & FRAGMENT:
            marks |= FRAGMENT
            line += "\n你收下半张旧海图。纸从井口撕开，只留下半圈井沿。"
    elif intent in ("puzzle", "up", "right", "down", "left"):
        if marks & JOINED:
            return marks, "海图已经拼好了。" + _ROUTE + _next(marks, place)
        if marks & _PIECES != _PIECES:
            return marks, "还不能拼图。" + _next(marks, place)
        if intent == "puzzle":
            question = "海图和拓印上各有半圈井沿。把它们合成一个井口，铁链垂进井里，该朝哪边？"
            clue = _VERSE if marks & WARNING else "想想提水时，松手的水桶会往哪儿去。"
            return marks, question + clue + "\n" + _DIRECTIONS
        if intent in _MISSES:
            return marks, _MISSES[intent] + "\n" + _DIRECTIONS
        marks |= JOINED
        line = _ROUTE
    elif intent == "maid":
        if place != _INN:
            return marks, _to_inn(place) + "到了店里再说「问侍者」。"
        name = "阿澜" if marks & JOINED else "侍者"
        line = f"{name}说：「{_maid(marks)}」"
        if marks & JOINED:
            marks |= REVEALED
    elif intent in ("secret", "credit"):
        if not marks & REVEALED:
            return marks, "还没见到绘图人。" + _next(marks, place)
        if marks & _DECIDED:
            return marks, "已经落笔，不能再改了。" + _next(marks, place)
        marks |= SECRET if intent == "secret" else CREDIT
        return marks, _next(marks, place)
    elif intent == "copy":
        if marks & RUBBING:
            return marks, "你已经有了井沿拓印。" + _next(marks, place)
        marks |= RUBBING | COPIED
        line = "你照描了旅人的井沿拓印。半圈浪纹间，垂着一条铁链。"
    elif intent == "learn":
        if marks & WARNING:
            return marks, "你已经记住了口诀。" + _VERSE
        if marks & JOINED:
            return marks, "海图已经拼好了。" + _next(marks, place)
        marks |= WARNING | TOLD
        line = "你记下了旅人耳语里的口诀。" + _VERSE
    else:
        return marks, "没听清。说「听海图」，听听已经找到的线索。"
    return marks, line + "\n" + _next(marks, place)
