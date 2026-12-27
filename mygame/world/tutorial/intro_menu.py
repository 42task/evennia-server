"""Chinese interactive introduction, adapted from Evennia's tutorial. See LICENSE.txt.

The practice cabin exists only inside the menu. Neither a disconnect nor a
server reload can strand a character or leave disposable rooms in the world.
"""

from evennia import CmdSet, Command, default_cmds
from evennia.utils.evmenu import EvMenu
from commands.chinese import CmdGuide, CmdPose
from commands.social import CmdChannel, CmdPage


class DemoCommandSetHelp(CmdSet):
    key = "Help Demo Set"
    priority = 2

    def at_cmdset_creation(self):
        self.add(CmdGuide())
        self.add(CmdChannel())


class DemoCommandSetComms(CmdSet):
    key = "Color Demo Set"
    priority = 2
    no_exits = True
    no_objs = True

    def at_cmdset_creation(self):
        self.add(CmdGuide())
        self.add(default_cmds.CmdSay())
        self.add(CmdPose())
        self.add(CmdPage())


class _CabinAction(Command):
    """在入门指南中练习观察、移动、拿取和放下。"""

    key = "look"
    aliases = [
        "l", "ls", "看", "门", "木门", "出门", "进门", "回屋", "door", "in", "entrance",
        "get", "drop", "inventory", "i", "inv", "背包", "拿", "放下",
    ]
    arg_regex = r"\s|$"

    def func(self):
        menu = self.caller.ndb._evmenu
        action = self.cmdstring
        target = self.args.strip().lower()
        if action in ("门", "木门", "出门", "进门", "回屋", "door", "in", "entrance"):
            menu.place = "meadow" if menu.place == "cabin" else "cabin"
        elif action in ("inventory", "i", "inv", "背包"):
            self.caller.msg("背包里有一块刻纹石。" if menu.stone == "bag" else "你的背包空空如也。")
            return
        elif action in ("get", "drop", "拿", "放下"):
            if target in ("牌", "木牌", "小木牌", "sign") and menu.place == "cabin":
                self.caller.msg("木牌牢牢钉在墙上，拿不下来。")
                return
            if target not in ("石", "石头", "刻纹石", "石块", "stone", "carved stone"):
                self.caller.msg("试试「拿 石头」或「放下 石头」。")
                return
            if action in ("get", "拿"):
                if menu.stone == menu.place:
                    menu.stone = "bag"
                    self.caller.msg("你捡起了刻纹石。输入「背包」看看。")
                else:
                    self.caller.msg("你脚边没有石头。")
            elif menu.stone == "bag":
                menu.stone = menu.place
                self.caller.msg("你放下了刻纹石。输入「下一页」继续。")
            else:
                self.caller.msg("你的背包里没有石头。")
            return
        elif target in ("木牌", "小木牌", "牌", "sign", "small wooden sign", "2-小", "small-2") and menu.place == "cabin":
            self.caller.msg("木牌上写着「好眼力！要去外头，输入 |w门|n 就能穿过木门。出门前也可以先 |w看 门|n。」")
            return
        elif target in ("门", "木门", "door"):
            self.caller.msg("门上刻着一行字「我是出口，输入我的名字就能通往另一头。」")
            return
        elif target in ("石", "石头", "刻纹石", "石块", "stone", "carved stone") and menu.stone in ("bag", menu.place):
            self.caller.msg("拳头大的石头上刻着「拿 石头」「背包」「放下 石头」。不妨依次试试。")
            return
        elif target in ("小", "small") and menu.place == "cabin":
            self.caller.msg("你想看小木屋，还是小木牌？试试「看 小木牌」。")
            return
        elif target and target not in ("小木屋", "木屋", "cozy", "这里", "四周", "草地", "meadow"):
            self.caller.msg("没看到这样的东西。输入「看」环顾四周。")
            return
        description = (
            "|c小木屋|n\n阳光穿窗而入，照亮墙上钉着的小木牌。试试 |w看 木牌|n。"
            if menu.place == "cabin" else "|c林间草地|n\n草木青葱，晴空如洗。身后的木门通回小屋。"
        )
        if menu.stone == menu.place:
            description += "\n草叶间露出一块刻纹石。试试 |w看 石头|n。" if menu.place == "meadow" else "\n地上有一块刻纹石。"
        self.caller.msg(description + "\n|w出口|n　木门")


class DemoCommandSetRoom(CmdSet):
    key = "Room Demo Set"
    priority = 2
    no_exits = True
    no_objs = True

    def at_cmdset_creation(self):
        self.add(CmdGuide())
        self.add(_CabinAction())


# Preserve the original section order and English navigation shortcuts.
_PAGES = (
    ("about_muds", "多人文字冒险",
     "这里的一切都用文字呈现。输入一道指令，世界就会给你回应。\n"
     "其他旅人也能同时探索这片海岸。你们可以相遇、交谈，一起寻找线索。"),
    ("about_evennia", "游戏世界如何运转",
     "服务器保存地点、人物和物品，每个地点都有自己的出口。\n"
     "同一个动作在不同地方可能产生不同结果。比如在桥上「看」会看到自己离岸还有多远。"),
    ("using webclient", "使用网页客户端",
     "在下方输入指令，按回车或点击右侧箭头发送。\n"
     "按住上档键，再按上下方向键可翻查输入记录，按回车可以换行。"),
    ("command_demo_help", "查询帮助",
     "试试 |w帮助|n 或 |w帮助 战斗|n。\n"
     "进入教学世界后，还可以用「提示」了解当前地点，或用「提示 木牌」了解某件物品。"),
    ("talk on channels", "频道交谈",
     "频道里的发言对所有接收该频道消息的人可见，不限于同一个房间。\n"
     "输入 |w频道|n 查看频道列表。不要把密码或密钥发到频道里。"),
    ("comms_demo_start", "说话与动作",
     "试试 |w说 有人想去古堡吗？|n 或 |w动作 整了整斗篷。|n\n"
     "周围的旅人都能看见你的话和动作。\n"
     "离开指南后，输入 |w对话|n 看看能和谁私聊。随时可以用「掌柜 你好」传音。"
     "碰见幽灵，也能问「幽灵 你在守护什么？」。当心，它可不会停手！\n"
     "输入 |w帮助 对话|n 了解智能对话的记忆和计费规则。"),
    ("paging_people", "私信",
     "输入 |w私信 账号名 = 消息|n，可以把话单独送给另一位玩家。\n"
     "如果对方就在身边，离开指南后也能用「耳语 人物名 = 消息」。"),
    ("testing_colors", "给文字上色",
     "用颜色标记强调关键词，结尾加 ||n 恢复原色。试试下面两句话。\n"
     "    说 海面有一盏||r红灯||n。\n    说 草木又||050绿||n了。\n"
     "不同客户端显示的颜色可能有所不同，重要线索也请写明白。"),
    ("command_demo_room", "在小木屋练习",
     "输入 |w看|n 环顾小木屋，接着 |w看 木牌|n。留心门外的石头。\n"
     "这里是练习场，移动和拿取不会影响正式冒险。练习完输入「下一页」。"),
    ("conclusions", "踏上旅途",
     "你已经学会探索、交谈和寻求帮助。离开指南后，输入 |w教学|n 进入序章，再输入 |w开始|n 出发。"),
)
_EXTRA = {
    "customizing the webclient": (
        "调整网页布局",
        "点击加号新建标签页，将标签拖到窗口边缘可分栏。点击菱形可以选择此栏接收的消息，"
        "齿轮用于调整字体等偏好。输入「测试 你好」可发送一条带测试标记的消息。",
        "using webclient",
    ),
    "post scriptum": (
        "继续探索",
        "想制作自己的文字世界？可以研究游戏的房间、出口和物品，看看不同指令如何改变场景。"
        "在教学世界里输入「提示」能了解不少设计细节。",
        "conclusions",
    ),
}
_DEMOS = {
    "command_demo_help": DemoCommandSetHelp, "talk on channels": DemoCommandSetHelp,
    "comms_demo_start": DemoCommandSetComms, "paging_people": DemoCommandSetComms,
    "testing_colors": DemoCommandSetComms, "command_demo_room": DemoCommandSetRoom,
}
_SECTIONS = (0, 1, 2, 3, 4, 7, 8, 9)


def _option(keys, dest, description=""):
    return {"key": keys, "goto": dest, "desc": description}


def _page(caller, raw_string, _current_nodename, **kwargs):
    name = _current_nodename
    demo = _DEMOS.get(name)
    for cmdset in set(_DEMOS.values()):
        if caller.cmdset.has(cmdset) and cmdset is not demo:
            caller.cmdset.remove(cmdset)
    if demo and not caller.cmdset.has(demo):
        caller.cmdset.add(demo)

    if name == "end":
        return "|g祝你旅途顺利！|n", []
    if name == "start":
        options = [_option(str(index), _PAGES[n][0], _PAGES[n][1])
                   for index, n in enumerate(_SECTIONS, 1)]
        options.append(_option(("下一页", "下一步", "继续", "next", "n"), _PAGES[0][0]))
        return "|g冒险入门指南|n\n输入章节编号跳转，或直接按回车从头开始。", options

    options = []
    if name in _EXTRA:
        title, text, previous = _EXTRA[name]
    else:
        index = next(i for i, page in enumerate(_PAGES) if page[0] == name)
        _, title, text = _PAGES[index]
        previous = _PAGES[index - 1][0] if index else "start"
        following = _PAGES[index + 1][0] if index + 1 < len(_PAGES) else "end"
        options.append(_option(("下一页", "下一步", "继续", "next", "n"), following))
        for node, (label, _, parent) in _EXTRA.items():
            if name == parent:
                options.append(_option(("更多", "extra"), node, label))
    options.append(_option(("上一页", "上一步", "返回", "back", "b"), previous))
    options.append(_option(("目录", "back to start", "start", "t"), "start"))
    return f"|g{title}|n\n{text}", options


class TutorialEvMenu(EvMenu):
    place = "cabin"
    stone = "meadow"

    def close_menu(self):
        for cmdset in set(_DEMOS.values()):
            self.caller.cmdset.remove(cmdset)
        super().close_menu()

    def parse_input(self, raw_string):
        cmd = raw_string.strip().lower()
        if cmd in ("退出", "退出指南", "退出入门", "结束", "q", "quit", "exit"):
            self.close_menu()
        elif cmd in ("帮助", "help", "h", "?"):
            self.msg("输入页面上的编号或选项。回车翻页，输入「退出指南」结束学习。")
        elif cmd in ("看", "look", "l"):
            self.display_nodetext()
        elif self.nodename == "customizing the webclient" and cmd.startswith(("测试 ", "test ")):
            self.caller.msg(("测试消息　" + raw_string.split(" ", 1)[1], {"type": "testing"}))
        elif not cmd:
            super().parse_input("下一页" if "下一页" in self.options else "上一页")
        elif cmd in self.options:
            super().parse_input(raw_string)
        else:
            self.msg("请输入页面列出的选项，或输入「退出指南」返回大厅。")

    def options_formatter(self, options):
        if not options:
            return ""
        items = [f"|lc{key}|lt|y{key}|n|le" + (f" {desc}" if desc else "") for key, desc in options]
        items.append("|lc退出指南|lt|y退出指南|n|le")
        delimiter = "\n" if len(items) > 6 else "　"
        return delimiter.join(items)


def init_menu(caller):
    nodes = {"start": _page, "end": _page, **dict.fromkeys(_EXTRA, _page)}
    nodes.update({name: _page for name, *_ in _PAGES})
    return TutorialEvMenu(caller, nodes)
