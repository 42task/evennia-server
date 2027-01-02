"""Chinese adaptation of Evennia 6.1 tutorial_world.rooms. See LICENSE.txt."""

import random

from django.conf import settings
from django.db import transaction

from evennia import (
    TICKER_HANDLER, CmdSet, Command, DefaultExit, DefaultRoom, create_object,
    default_cmds, search_object, syscmdkeys, utils,
)
from commands.innkeeper import CmdInnkeeper
from typeclasses.objects import ChineseAppearance, Object
from world import endings
from world.story_links import send_hint
from .objects import LightSource, _visible_coast_room

_SEARCH_AT_RESULT = utils.object_from_module(settings.SEARCH_AT_RESULT)


class CmdTutorial(Command):
    """提示 [目标]。查看所在地点或指定物品的玩法说明。"""

    key = "tutorial"
    aliases = ["tut", "提示", "教学", "教程"]
    help_category = "教学世界"

    def func(self):
        target = self.caller.search(self.args.strip()) if self.args.strip() else self.obj
        if target:
            text = target.db.tutorial_info or "这里暂时没有更多提示。"
            # Existing tutorial_info is persisted per object. Only mark explicit
            # examples, not the exit warning or arbitrary builder-written text.
            send_hint(
                self.caller, f"|G{text}|n\n\n想中途结束冒险，可以输入 |w放弃|n。",
                "看 古堡", "看 大海", "读 木牌", "看 木牌", "爬树", "进店", "取武器", "出店",
                "东", "西", "钻洞", "攀链", "摸索", "点燃 木片", "看 树根石墙", "移动 红根 左", "下",
            )


class CmdTutorialSetDetail(default_cmds.MuxCommand):
    """设置细节 名称;别名 = 描述。为房间添加可供观察的细节。"""

    key = "@detail"
    aliases = ["设细节", "设置细节"]
    locks = "cmd:perm(Builder)"
    help_category = "教学世界"

    def func(self):
        if not self.lhs or not self.rhs:
            self.caller.msg("用法：设置细节 名称 = 描述")
            return
        if not hasattr(self.obj, "set_detail"):
            self.caller.msg(f"无法在{self.obj}设置细节。")
            return
        for name in self.lhs.split(";"):
            self.obj.set_detail(name.strip(), self.rhs)
        self.caller.msg(f"已为「{self.lhs}」设置细节。")


LOOK_ALIASES = ["l", "ls", "看", "查看", "观察", "环顾", "看看", "环顾四周"]


class CmdTutorialLook(default_cmds.CmdLook):
    """看 [目标]。环顾四周，或仔细查看身边的事物和场景细节。"""

    aliases = LOOK_ALIASES
    help_category = "教学世界"

    def func(self):
        caller = self.caller
        args = self.args.strip()
        location = caller.location
        if not location:
            caller.msg("你暂时身处虚空，四周空无一物。", coast_story=dict(kind="narration", event="look"))
            return
        if args in ("", "四周", "周围", "这里", "here", "房间"):
            target = location
        elif args in ("我", "自己", "自身", "me", "self"):
            target = caller
        else:
            matches = caller.search(
                args, candidates=location.contents + caller.contents, use_nicks=True, quiet=True
            )
            if len(matches) != 1:
                detail = self.obj.return_detail(args)
                if detail:
                    caller.msg(detail, coast_story=dict(kind="narration", event="look"))
                    # 店主 is a room detail. Never credit ambiguous search
                    # matches or a player or item with the same name.
                    if not matches and args == "店主" and _visible_coast_room(caller, self.obj, 17):
                        from world.tide_service import observed

                        observed(caller, "看 店主")
                else:
                    _SEARCH_AT_RESULT(matches, caller, args)
                return
            target = matches[0]
        if not target.access(caller, "view"):
            caller.msg(f"你没有看到「{args}」。", coast_story=dict(kind="result", event="look", outcome="failure"))
            return
        caller.msg(caller.at_look(target), coast_story=dict(kind="narration", event="look"))
        if args not in ("古井", "掌柜") or target.key != args or target.location != location:
            return
        from typeclasses.ai_npc import Innkeeper
        from world.tide_service import observed

        if args == "古井" and isinstance(target, Object) and _visible_coast_room(caller, location, 9):
            observed(caller, "看 古井")
        elif args == "掌柜" and isinstance(target, Innkeeper) and _visible_coast_room(caller, location, 17):
            observed(caller, "看 掌柜")


class CmdTutorialGiveUp(default_cmds.MuxCommand):
    """放弃本次冒险。临时装备和谜题进度会清除，之后仍可重新开始。"""

    key = "give up"
    aliases = ["abort", "放弃", "放弃冒险", "中止冒险"]
    help_category = "教学世界"

    def func(self):
        # The other OutroRoom is the victory epilogue, not the abort destination.
        outro = OutroRoom.objects.filter(db_key="暂别旅途").order_by("pk").first() or OutroRoom.objects.all().first()
        if not outro:
            self.caller.msg("找不到离开教学世界的出口，请联系管理员。")
            return
        self.caller.move_to(outro, move_type="give_up")


class CmdStandWatch(Command):
    """在古墓取得神兵后，可接替尚未被击败的幽灵守夜，结束本次冒险。"""

    key = endings.WATCH
    arg_regex = r"^$"
    help_category = "教学世界"

    def func(self):
        door = endings.watch_exit(self.caller)
        if not door:
            self.caller.msg("这里还不能接替守夜。", coast_story=dict(kind="result", event="stand_watch", outcome="failure"))
            return
        self.caller.move_to(door.destination, move_type="stand_watch", exit_obj=door)


class TutorialRoomCmdSet(CmdSet):
    key = "tutorial_cmdset"
    priority = 1

    def at_cmdset_creation(self):
        self.add(CmdTutorial())
        self.add(CmdTutorialSetDetail())
        self.add(CmdTutorialLook())
        self.add(CmdTutorialGiveUp())
        self.add(CmdStandWatch())


class TutorialRoom(ChineseAppearance, DefaultRoom):
    __applabel__ = "tutorial_zh"

    def at_object_creation(self):
        super().at_object_creation()
        self.db.tutorial_info = "输入「提示」可查看所在场景的玩法，输入「提示 物品名」可了解物品的用途。"
        self.cmdset.add_default(TutorialRoomCmdSet)

    def at_object_receive(self, new_arrival, source_location, move_type="move", **kwargs):
        if new_arrival.ndb.batch_batchmode or not new_arrival.has_account:
            return
        for obj in self.contents_get(exclude=new_arrival):
            if hasattr(obj, "at_new_arrival"):
                obj.at_new_arrival(new_arrival)

    def return_detail(self, detailkey):
        return (self.db.details or {}).get(detailkey.strip().lower())

    def set_detail(self, detailkey, description):
        if self.db.details is None:
            self.db.details = {}
        self.db.details[detailkey.strip().lower()] = description


class TutorialStartExit(DefaultExit):
    __applabel__ = "tutorial_zh"

    def at_object_creation(self):
        super().at_object_creation()
        self.cmdset.add(CmdSetEvenniaIntro, persistent=True)


WEATHER_STRINGS = (
    "铁灰色的天幕压得更低，雨声骤然密了。",
    "一阵狂风把雨水迎面甩来，纵然裹着斗篷，你还是打了个寒战。",
    "雨势稍歇，天边透出一线微光。",
    "你刚觉得雨要停，倾盆大雨又劈头盖脸地浇了下来。",
    "豆大的雨点砸在肩头，远处滚过一阵闷雷。",
    "风声陡然尖厉起来，冰冷的雨珠打得你睁不开眼。",
    "几道闪电划破天幕，紧接着便是震耳欲聋的雷鸣。",
    "雨幕厚得连伸出去的手也看不清了。再这样下去，衣服准得湿透。",
    "几道惊雷接连劈落，西边林中的树梢亮得刺眼。",
    "远处传来一声悠长的嚎叫，不知是狗还是狼。",
    "浓云飞快地掠过头顶，将压了一路的雨水尽数倾下。",
)


class WeatherRoom(TutorialRoom):
    __applabel__ = "tutorial_zh"

    def at_object_creation(self):
        super().at_object_creation()
        self.db.interval = random.randint(50, 70)
        TICKER_HANDLER.add(interval=self.db.interval, callback=self.update_weather, idstring="tutorial")
        self.db.tutorial_info = "室外的风雨声会随时间变化，不时留意周围的动静。"

    def update_weather(self, *args, **kwargs):
        if random.random() < 0.2:
            self.msg_contents("|w%s|n" % random.choice(WEATHER_STRINGS),
                              coast_story=dict(kind="environment", event="weather", audience="room"))


class CmdEvenniaIntro(Command):
    """入门。打开互动指南，练习探索、移动和交谈。"""

    key = "intro"
    aliases = ["入门", "入门指南", "新手指南"]
    help_category = "教学世界"

    def func(self):
        from .intro_menu import init_menu

        init_menu(self.caller)


class CmdSetEvenniaIntro(CmdSet):
    key = "Evennia Intro StartSet"

    def at_cmdset_creation(self):
        self.add(CmdEvenniaIntro())


class IntroRoom(TutorialRoom):
    __applabel__ = "tutorial_zh"

    def at_object_creation(self):
        super().at_object_creation()
        self.db.tutorial_info = "踏入序章时，角色会获得冒险所需的生命值。"

    def at_object_receive(self, character, source_location, move_type="move", **kwargs):
        if character.ndb.batch_batchmode or not character.has_account:
            return
        health = self.db.char_health or 20
        character.db.health = character.db.health_max = health
        character.tags.remove(endings.VICTORY_TAG, category="tutorial_world")
        if character.is_superuser:
            character.msg("|r你正以管理员身份游玩，部分机关和谜题会忽略你。输入 |w降权|r 即可体验普通玩家的旅程。|n")
        elif character.account and not character.account.attributes.get("_quell"):
            character.account.execute_cmd("quell")


# The five positions share one room. Each character has an independent position.
def _cross(caller, bridge, step):
    position = (caller.db.tutorial_bridge_position or 0) + step
    direction = "东" if step > 0 else "西"
    if not 0 <= position <= 4:
        exits = search_object(bridge.db.east_exit if step > 0 else bridge.db.west_exit)
        if exits:
            caller.move_to(exits[0], move_type="traverse")
        else:
            caller.msg(f"吊桥{direction}端的出口失效了，请联系管理员。")
        return
    caller.db.tutorial_bridge_position = position
    bridge.msg_contents("{traveler}扶着绳索，朝" + direction + "挪了一步。", mapping={"traveler": caller},
                        exclude=caller, coast_story=dict(kind="action", event="bridge_step", audience="room"))
    caller.execute_cmd("look")


class CmdEast(Command):
    """东。沿吊桥向城堡方向走一步。"""

    key = "east"
    aliases = ["e", "东", "向东", "往东", "东行"]
    help_category = "教学世界"

    def func(self):
        _cross(self.caller, self.obj, 1)


class CmdWest(Command):
    """西。沿吊桥向风暴海崖走一步。"""

    key = "west"
    aliases = ["w", "西", "向西", "往西", "西行"]
    help_category = "教学世界"

    def func(self):
        _cross(self.caller, self.obj, -1)


BRIDGE_POS_MESSAGES = (
    "你紧靠吊桥西端的石柱。再往西一步就能回到风暴海崖。",
    "脚下的桥面朝东陡然下斜，通往吊桥最低处的桥心。",
    "你已走到|w桥心|n。两岸看起来一样遥远。",
    "脚下的桥面朝西陡然下斜，身旁的绳索绷得笔直。",
    "吊桥东端的石柱就在手边。再往东一步便是残破门楼。",
)
BRIDGE_MOODS = (
    "吊桥在风里摇晃。",
    "绳索绷紧，发出令人牙酸的吱嘎声。",
    "桥身摇得厉害，你抓紧了两侧的粗绳。",
    "城堡那边传来野兽的长嚎，听起来像一条大狗。",
    "脚下的木板吱吱作响，似乎撑不了多久了。",
    "深渊底下，怒涛咆哮着撞上海崖，浪头像要够到你的脚尖。",
    "身后几块碎木松脱，转眼便落入深渊！",
    "狂风卷过，吊桥猛地朝一边歪去。",
    "一块木板从脚下翻落，你悬在半空，险些脱手……",
    "掌心里的麻绳断了几股，你踉跄着稳住了身子。",
)
FALL_MESSAGE = (
    "咔嚓！脚下的木板突然裂开，你直直坠了下去！\n"
    "你拼命去抓旁边的木板，指尖只在板沿擦了一下。借着这一下，你荡向西边的崖壁……\n"
    "眼前一黑，风声也消失了。\n"
)


class CmdLookBridge(Command):
    """看。查看自己在桥上的位置。桥板松动，别在上面停留太久。"""

    key = "look"
    aliases = LOOK_ALIASES
    help_category = "教学世界"

    def func(self):
        caller = self.caller
        pos = caller.db.tutorial_bridge_position or 0
        message = (
            f"|c{self.obj.key}|n\n{BRIDGE_POS_MESSAGES[pos]}\n{random.choice(BRIDGE_MOODS)}"
            "\n|w东|n 通往残破门楼　|w西|n 通往风暴海崖"
        )
        others = [o.get_display_name(caller) for o in self.obj.contents_get(exclude=caller) if o.has_account]
        if others:
            message += "\n同在桥上的还有" + "、".join(others) + "。"
        caller.msg(message, coast_story=dict(kind="narration", event="look"))
        if pos < 3 and not caller.is_superuser and random.random() < 0.05:
            exits = search_object(self.obj.db.fall_exit)
            if exits:
                caller.msg(f"|r{FALL_MESSAGE}|n",
                           coast_story=dict(kind="result", event="bridge_fall", outcome="failure"))
                caller.move_to(exits[0], quiet=True, move_type="fall")
                self.obj.msg_contents("{traveler}脚下的木板突然断裂，人也从桥上落了下去！",
                                      mapping={"traveler": caller},
                                      coast_story=dict(kind="result", event="bridge_fall", audience="room"))


class CmdBridgeHelp(Command):
    """帮助。查看吊桥上的行走方式。"""

    key = "help"
    aliases = ["h", "?", "帮助", "求助"]
    help_category = "教学世界"

    def func(self):
        send_hint(self.caller, "抓牢绳索。输入 |w东|n 向城堡挪一步，输入 |w西|n 朝海崖退一步。桥上风大，当心脚下！",
                  "东", "西")


class BridgeCmdSet(CmdSet):
    key = "Bridge commands"
    priority = 2

    def at_cmdset_creation(self):
        self.add(CmdTutorial())
        self.add(CmdEast())
        self.add(CmdWest())
        self.add(CmdLookBridge())
        self.add(CmdBridgeHelp())


BRIDGE_WEATHER = (
    "雨势渐强，桥板越发湿滑。",
    "一阵狂风裹着雨点迎面扑来。",
    "雨小了些，云缝间透出一丝亮光。",
    "一声惊雷在近处炸开，震得吊桥一颤。",
    "沉重的雨点劈啪作响。远处传来一声明晰的犬嗥。",
    "狂风尖啸着掠过，吊桥在你脚下来回摆荡。",
    "一只大鸟从头顶掠过，发出一声凄厉的尖啸，随即消失在暮色里。",
    "吊桥在风中左右摇摆。",
    "桥下，一道巨浪猛地拍碎在礁石上。",
    "废墟深处隐约传来一阵非人的嚎叫。也许只是风声。",
)


class BridgeRoom(WeatherRoom):
    __applabel__ = "tutorial_zh"

    def at_object_creation(self):
        super().at_object_creation()
        self.db.west_exit = "cliff"
        self.db.east_exit = "gate"
        self.db.fall_exit = "cliffledge"
        self.cmdset.add(BridgeCmdSet, persistent=True)
        self.locks.add("view:false()")

    def update_weather(self, *args, **kwargs):
        if random.random() < 0.8:
            self.msg_contents("|w%s|n" % random.choice(BRIDGE_WEATHER),
                              coast_story=dict(kind="environment", event="weather", audience="room"))

    def at_object_receive(self, character, source_location, move_type="move", **kwargs):
        if character.ndb.batch_batchmode or not character.has_account:
            return
        east = search_object(self.db.east_exit)
        if not (east and search_object(self.db.west_exit) and search_object(self.db.fall_exit)):
            character.msg("吊桥的去向配置不全。你暂时停在西端，请联系管理员。")
            character.db.tutorial_bridge_position = 0
            return
        from_castle = source_location == east[0] or (source_location and source_location.db.storm_number == 29)
        character.db.tutorial_bridge_position = 4 if from_castle else 0
        character.execute_cmd("look")

    def at_object_leave(self, character, target_location, move_type="move", **kwargs):
        if character.has_account:
            del character.db.tutorial_bridge_position


DARK_MESSAGES = (
    "四周一片漆黑。你不禁担心，有什么怪物正在暗处等你。",
    "你在黑暗中摸了半天，什么也没找到。",
    "你摸索着往前走，指尖狠狠撞上了什么。好疼！",
    "眼前伸手不见五指，你胡乱抓了几下，只捞到一把空气。",
    "脚下的石地凹凸不平，你差点绊倒。",
    "黑暗中，近旁仿佛有谁在呼吸……兴许是你听错了。",
    "指尖触到一个硬物，拾起来一摸，只是一块石头。",
    "你一头撞在墙上。墙面爬满了湿漉漉的藤蔓，恐怕点不着。",
    "空气里弥漫着一股潮湿的土腥味。你大概在很深的地底。",
)
ALREADY_LIGHTSOURCE = "松脂木片就在手里。输入 |w点燃 木片|n，用随身的火石引火。"
FOUND_LIGHTSOURCE = (
    "手指在墙角碰到一片碎木。闻起来有股松脂味，摸着还算干燥！\n"
    "你把木片攥在手里，掏出随身的火石。输入 |w点燃 木片|n 试试。"
)


class CmdLookDark(Command):
    """摸索。仔细搜索黑暗的角落，多试几次说不定能找到引火的东西。"""

    key = "look"
    aliases = [*LOOK_ALIASES, "feel", "search", "feel around", "fiddle", "摸索", "摸", "搜索", "寻找", "搜寻"]
    help_category = "教学世界"

    def func(self):
        caller = self.caller
        if any(isinstance(obj, LightSource) for obj in caller.contents):
            send_hint(caller, ALREADY_LIGHTSOURCE, "点燃 木片")
            return
        attempts = caller.ndb.dark_searches or 0
        if attempts < 4 and random.random() < 0.90:
            caller.msg(random.choice(DARK_MESSAGES), coast_story=dict(kind="result", event="search", outcome="failure"))
            caller.ndb.dark_searches = attempts + 1
            return
        create_object(LightSource, key="松脂木片", aliases=["木片", "松脂", "splinter"], location=caller)
        send_hint(caller, FOUND_LIGHTSOURCE, "点燃 木片",
                  coast_story=dict(kind="result", event="search", outcome="success"))


class CmdDarkHelp(Command):
    """帮助。了解如何在黑暗中寻找光源。"""

    key = "help"
    aliases = ["h", "?", "帮助", "求助"]
    help_category = "教学世界"

    def func(self):
        send_hint(self.caller, "先找点能引火的东西。输入 |w摸索|n 搜寻四周，一次找不到就再试几次。", "摸索")


class CmdDarkNoMatch(Command):
    """提示尚未找到光源的旅人。"""

    key = syscmdkeys.CMD_NOMATCH

    def func(self):
        send_hint(self.caller, "黑暗中什么也做不了。试试 |w摸索|n，找到木片后输入 |w点燃 木片|n。",
                  "摸索", "点燃 木片")


class DarkCmdSet(CmdSet):
    key = "darkroom_cmdset"
    mergetype = "Replace"
    priority = 2

    def at_cmdset_creation(self):
        # Darkness replaces exploration commands. Keep communication available
        # when a defeated traveller is separated from the rest of their party.
        from commands.parties import PARTY_COMMANDS
        from commands.social import CmdChannel, CmdPage

        for cmd in (*PARTY_COMMANDS, CmdChannel, CmdPage):
            self.add(cmd())
        self.add(CmdTutorial())
        self.add(CmdTutorialGiveUp())
        self.add(CmdLookDark())
        self.add(CmdDarkHelp())
        self.add(CmdDarkNoMatch())
        self.add(CmdInnkeeper())
        self.add(default_cmds.CmdSay())
        self.add(default_cmds.CmdQuit())
        self.add(default_cmds.CmdHome())


class DarkRoom(TutorialRoom):
    __applabel__ = "tutorial_zh"

    def at_object_creation(self):
        super().at_object_creation()
        self.db.tutorial_info = "地牢里光线昏暗。找到光源后，你才能看清四周的机关。"
        self.db.is_lit = False
        self.locks.add("view:false()")
        self.cmdset.add(DarkCmdSet, persistent=True)

    def at_init(self):
        self.check_light_state()

    def _carries_light(self, obj):
        return (
            obj.is_superuser
            or obj.ndb.batch_batchmode
            or obj.db.is_giving_light
            or any(item.db.is_giving_light for item in obj.contents)
        )

    def check_light_state(self, exclude=None):
        present = [obj for obj in self.contents if obj != exclude]
        lit = any(self._carries_light(obj) for obj in present)
        self.locks.add("view:all()" if lit else "view:false()")
        if lit and self.cmdset.has(DarkCmdSet):
            self.cmdset.remove(DarkCmdSet)
        elif not lit and not self.cmdset.has(DarkCmdSet):
            self.cmdset.add(DarkCmdSet, persistent=True)
        self.db.is_lit = lit
        for obj in present:
            if obj.has_account:
                if lit:
                    send_hint(obj, "光亮驱散了黑暗。输入 |w看|n，仔细打量四周。", "看",
                              coast_story=dict(kind="environment", event="light", audience="room"))
                else:
                    send_hint(obj, "地牢里一片漆黑。输入 |w摸索|n，试着找点能引火的东西。", "摸索",
                              coast_story=dict(kind="environment", event="dark", audience="room"))

    def at_object_receive(self, obj, source_location, move_type="move", **kwargs):
        if obj.has_account:
            obj.db.health = obj.db.health_max or 20
        if obj.has_account or obj.ndb.batch_batchmode or obj.db.is_giving_light:
            self.check_light_state()

    def at_object_leave(self, obj, target_location, move_type="move", **kwargs):
        self.check_light_state(exclude=obj)


class TeleportRoom(TutorialRoom):
    """The obelisk's last image identifies a safe tomb for this visitor."""

    __applabel__ = "tutorial_zh"

    def at_object_creation(self):
        super().at_object_creation()
        self.db.puzzle_value = 1
        self.db.success_teleport_msg = "你找对了墓道！"
        self.db.success_teleport_to = "tut#15"
        self.db.failure_teleport_msg = "地面塌陷，你落入了黑暗之中！"
        self.db.failure_teleport_to = "tut#08"

    def at_object_receive(self, character, source_location, move_type="move", **kwargs):
        if not character.has_account or character.ndb.batch_batchmode:
            return
        success = str(character.db.puzzle_clue) == str(self.db.puzzle_value)
        destinations = search_object(self.db.success_teleport_to if success else self.db.failure_teleport_to)
        if len(destinations) != 1:
            character.msg("墓道尽头的机关出了故障，请联系管理员。")
            return
        target = destinations[0]
        if character.is_superuser:
            character.msg(f"管理员不受机关影响。普通旅人会被送往{target.key}。")
            return
        character.msg(self.db.success_teleport_msg if success else self.db.failure_teleport_msg,
                      coast_story=dict(kind="result", event="tomb", outcome="success" if success else "failure"))
        # The outer move is still in progress and will handle at_post_move once.
        if character.move_to(target, quiet=True, move_hooks=False, move_type="teleport"):
            # The public destination may have overflowed to a different copy.
            character.location.at_object_receive(character, self)


class OutroRoom(TutorialRoom):
    __applabel__ = "tutorial_zh"

    def at_object_creation(self):
        super().at_object_creation()
        self.db.tutorial_info = "抵达这里时，本次冒险中的临时物品和谜题进度会清除。"

    @transaction.atomic
    def at_object_receive(self, character, source_location, move_type="move", **kwargs):
        if character.ndb.batch_batchmode or not character.has_account:
            return
        endings.award(character, source_location, self, move_type)
        for attr in ("health_max", "health", "last_climbed", "puzzle_clue",
                     "combat_parry_mode", "tutorial_bridge_position"):
            character.attributes.remove(attr)
        character.ndb.dark_searches = 0
        for obj in character.contents:
            if obj.typeclass_path.startswith(("world.tutorial.", "evennia.contrib.tutorials.tutorial_world.")):
                obj.delete()
        character.tags.clear(category="tutorial_world")

    def at_object_leave(self, character, destination, move_type="move", **kwargs):
        if character.account and character.account.attributes.get("_quell"):
            character.account.execute_cmd("unquell")
