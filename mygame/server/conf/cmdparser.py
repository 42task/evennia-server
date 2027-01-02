"""Normalize Chinese player input before Evennia checks the active command set and locks."""

import re
from evennia.commands.cmdparser import cmdparser as evennia_parser

from world.tide_words import normalize_chart

# Keep command keys stable for scripts, room overrides, locks and English clients.
WORDS = {
    "看": "look", "观察": "look", "查看": "look", "看看": "look", "环顾": "look",
    "帮助": "help", "指令": "help", "命令": "help", "菜单": "help", "提示": "tutorial",
    "教学提示": "tutorial", "入门": "intro", "放弃": "give up", "放弃冒险": "give up",
    "背包": "inventory", "行囊": "inventory", "物品": "inventory", "物品栏": "inventory",
    "拿": "get", "拿起": "get", "拾取": "get", "捡起": "get", "捡": "get", "取": "get",
    "丢": "drop", "丢下": "drop", "放下": "drop", "扔掉": "drop", "给": "give", "交给": "give",
    "说": "say", "说话": "say", "喊": "say", "悄悄话": "whisper", "耳语": "whisper", "动作": "pose",
    "描述自己": "setdesc", "设置描述": "setdesc", "别名": "nick", "权限": "access", "回家": "home",
    "退出": "quit", "登出": "quit", "退出游戏": "quit", "断开": "quit",
    "在线": "who", "谁在线": "who", "在线玩家": "who", "时间": "time", "关于": "about",
    "返回角色": "ic", "进入游戏": "ic", "选择角色": "ic", "离开角色": "ooc", "暂离": "ooc",
    "创建角色": "charcreate", "删除角色": "chardelete", "修改密码": "password",
    "降权": "quell", "恢复权限": "unquell", "设置": "option", "样式": "style", "颜色": "color",
    "频道": "channel", "私信": "page", "编码": "encoding", "读屏": "screenreader",
    "取武器": "get weapon", "领武器": "get weapon", "拿武器": "get weapon", "领取武器": "get weapon",
}
# Don't split room/exit names such as “开始冒险” or free-form speech.
VERBS = sorted((
    "观察", "查看", "看看", "看", "帮助", "提示", "读", "阅读", "拿起", "拾取", "捡起", "捡",
    "拿", "取", "丢下", "丢", "放下", "扔掉", "攻击", "刺击", "劈砍", "掌柜", "幽灵", "对话", "移动",
    "点燃", "爬上", "说话", "说", "动作", "悄悄话", "耳语", "私信", "给",
), key=len, reverse=True)
DIRECTION = re.compile(r"^(?:往|向|朝|走向|走)?([东南西北上下])(?:边|面|方|走|去|行|前进)?$")
# “上桥” and “出店” are literal exit names, not composed movement commands.


def normalize(raw):
    raw = raw.strip()
    if not raw:
        return raw
    if chart := normalize_chart(raw):
        return chart
    if match := DIRECTION.fullmatch(raw):
        return match[1]
    if raw in ("看四周", "看周围", "环顾四周", "看这里", "看房间", "看看四周", "看看周围", "看一下"):
        return "look"
    if raw in ("？", "怎么做", "怎么玩"):
        return "help"
    if raw.startswith(("走 ", "去 ", "前往 ")):
        return raw.split(maxsplit=1)[1].strip()
    if raw in WORDS:
        return WORDS[raw]
    verb, _, rest = raw.partition(" ")
    stem, slash, switches = verb.partition("/")
    if slash and stem in ("频道", "私信", "别名", "样式", "设置"):
        return f"{WORDS[stem]}/{switches} {rest.replace('＝', '=', 1)}".strip()
    if verb not in WORDS and verb not in ("掌柜", "幽灵", "对话"):
        for prefix in VERBS:
            if raw.startswith(prefix) and len(raw) > len(prefix):
                verb, rest = prefix, raw[len(prefix):].lstrip()
                break
    if verb in ("掌柜", "幽灵", "对话"):
        return (verb + " " + rest.lstrip("，,：: ")).strip()
    command = WORDS.get(verb, verb)
    if command in ("look", "tutorial"):
        if rest in ("我", "自己", "本人", "我自己"):
            rest = "me"
        if rest in ("周围", "四周", "这里", "当前房间", "房间"):
            rest = ""
    if command in ("get", "拿", "取") and rest == "武器":
        return "get weapon"
    if command in ("whisper", "give", "page", "channel", "nick", "option", "style"):
        rest = rest.replace("＝", "=", 1)
    if verb != command or verb in VERBS:
        return f"{command} {rest}".strip()
    return raw


def cmdparser(raw_string, cmdset, caller, match_index=None, **kwargs):
    raw = normalize(raw_string)
    matches = evennia_parser(raw, cmdset, caller, match_index=match_index, **kwargs)
    if not matches and raw != raw_string:
        return evennia_parser(raw_string, cmdset, caller, match_index=match_index, **kwargs)
    return matches
