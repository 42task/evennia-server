"""Exact spoken actions shared by the command parser, game and Portal."""

ACTIONS = {
    "听海图": "status", "放下海图": "pause", "拓印井沿": "trace", "辨认刻痕": "mark",
    "问掌柜海图": "keeper", "拼合海图": "puzzle", "问侍者": "maid",
    "铁链朝上": "up", "铁链朝右": "right", "铁链朝下": "down", "铁链朝左": "left",
    "替她保密": "secret", "记下绘图人": "credit",
    "展示拓印": "show", "展示口诀": "tell", "照描井纹": "copy", "记下口诀": "learn",
}
CONFIRM = ("替她保密", "记下绘图人", "展示拓印", "展示口诀")
TARGETED = {"分享拓印": "show", "分享口诀": "tell"}
_ALIASES = {
    "海图": "help 海图", "半张海图": "help 海图", "看海图": "help 海图", "查看海图": "help 海图",
    "再听海图": "听海图", "重听海图线索": "重听海图",
    "先放下海图": "放下海图", "暂停海图": "放下海图", "不玩海图": "放下海图",
    "暂时不玩海图": "放下海图",
    "拓井": "拓印井沿", "读刻痕": "辨认刻痕", "追问海图": "问掌柜海图",
    "拼海图": "拼合海图", "拼图": "拼合海图", "见侍者": "问侍者", "问小二": "问侍者",
}
for _side in "上右下左":
    for _prefix in ("拼合海图", "拼海图", "拼图", "把铁链朝", "铁链向"):
        _ALIASES[_prefix + _side] = "铁链朝" + _side


def normalize_chart(raw):
    # Leave unqualified directions, player speech and NPC questions alone.
    if len(raw) <= 24:
        word = "".join(raw.split()).rstrip("。！!")
        return word if word in ACTIONS else _ALIASES.get(word)
