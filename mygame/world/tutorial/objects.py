"""教学世界的物件、机关和战斗。改编自 Evennia 6.1 的 tutorial_world.objects。

Original tutorial world by Griatch (2011). See LICENSE.txt in this package.
"""

import random
import re

from evennia import CmdSet, Command, DefaultExit, DefaultObject
from evennia.prototypes.spawner import spawn
from evennia.utils import delay, search
from typeclasses.objects import ObjectParent
from world.dialogue import item_refusal
from world.story_links import send_hint


def _visible_coast_room(caller, room, number):
    """Check the map entry, including public copies, not a room's display name."""
    from world.lines import place
    from world.localize import LABELS

    if not room or caller.location != room or room.key != LABELS[number][1]:
        return False
    where = place(room)
    return bool(where and where.region == "coast" and where.number == number and room.access(caller, "view"))


class TutorialObject(ObjectParent, DefaultObject):
    __applabel__ = "tutorial_zh"

    def at_object_creation(self):
        super().at_object_creation()
        self.db.tutorial_info = "这件物品没有额外的教学说明。"

    def reset(self):
        self.location = self.home


class _ItemCommand(Command):
    """道具指令允许中文动词与宾语连写。"""

    help_category = "教学世界"
    arg_regex = r"^(?:\s|/|$|[一-鿿])"


class CmdRead(_ItemCommand):
    """读 木牌

    阅读物品上的文字。也可以直接输入「读」。
    """

    key = "read"
    aliases = ["读", "阅读", "读一读", "读牌"]

    def func(self):
        name = self.args.strip()
        obj = self.caller.search(name) if name else self.obj
        if not obj:
            return
        if obj.db.readable_text:
            self.caller.msg(f"你凑近|C{obj.key}|n，读到上面的字迹。\n\n{obj.db.readable_text}",
                            coast_story=dict(kind="result", event="read", outcome="success"))
            if (name == "木牌" and obj == self.obj and obj.key == name
                    and isinstance(obj, TutorialReadable) and obj.access(self.caller, "view")
                    and _visible_coast_room(self.caller, obj.location, 9)):
                from world.tide_service import observed

                observed(self.caller, "读 木牌")
        else:
            self.caller.msg(f"{obj.key}上没有可读的文字。", coast_story=dict(kind="result", event="read", outcome="failure"))


class CmdSetReadable(CmdSet):
    def at_cmdset_creation(self):
        self.add(CmdRead())


class TutorialReadable(TutorialObject):
    __applabel__ = "tutorial_zh"

    def at_object_creation(self):
        super().at_object_creation()
        self.db.tutorial_info = "这件物品自带「读」指令，可以查看上面的文字。"
        self.db.readable_text = f"{self.key}上一个字也没有。"
        self.cmdset.add_default(CmdSetReadable, persistent=True)


class CmdClimb(_ItemCommand):
    """爬树

    爬上老树，站在高处观察四周。
    """

    key = "climb"
    aliases = ["爬", "爬上", "攀爬", "攀登", "爬树"]

    def func(self):
        name = self.args.strip()
        if self.cmdstring == "爬树" and not name:
            obj = self.obj
        elif name:
            obj = self.caller.search(name)
        else:
            send_hint(self.caller, "你想爬上什么？试试 |w爬树|n。", "爬树")
            return
        if not obj:
            return
        if obj != self.obj:
            self.caller.msg("你试了几次，始终找不到落脚的地方。",
                            coast_story=dict(kind="result", event="climb", outcome="failure"))
            return
        self.caller.msg(obj.db.climb_text or f"你爬上{obj.key}，四下张望了一阵，又爬了下来。",
                        coast_story=dict(kind="result", event="climb", outcome="success"))
        self.caller.tags.add("tutorial_climbed_tree", category="tutorial_world")


class CmdSetClimbable(CmdSet):
    def at_cmdset_creation(self):
        self.add(CmdClimb())


class TutorialClimbable(TutorialObject):
    __applabel__ = "tutorial_zh"

    def at_object_creation(self):
        super().at_object_creation()
        self.cmdset.add_default(CmdSetClimbable, persistent=True)


class Obelisk(TutorialObject):
    __applabel__ = "tutorial_zh"

    def at_object_creation(self):
        super().at_object_creation()
        self.db.tutorial_info = "碑上的图案每次都可能不同。你最后看到的图案会成为一道谜题的线索。"
        self.db.puzzle_descs = ["你只看见一块平平无奇的石板。"]
        self.locks.add("get:false()")

    def return_appearance(self, caller, **kwargs):
        descs = self.db.puzzle_descs
        clue = random.randrange(len(descs))
        self.db.desc = (
            "你凝视着方尖碑，石面仿佛荡起水波。几幅图景交叠变幻，转瞬即逝。\n" + descs[clue]
        )
        # 五座墓室按原题序号匹配，不用中文房间名作键。
        caller.db.puzzle_clue = clue
        return super().return_appearance(caller, **kwargs)


class CmdLight(_ItemCommand):
    """点燃 木片

    手上有蘸着松脂的木片时，输入「点燃」就能照亮周围。木片只能燃烧三分钟。
    """

    key = "on"
    aliases = ["light", "burn", "点燃", "点火", "点亮", "引燃"]
    locks = "cmd:holds()"

    def func(self):
        if self.obj.light():
            self.caller.msg(f"你点燃了{self.obj.key}，火苗轻轻跳动起来。",
                            coast_story=dict(kind="result", event="ignite", outcome="success"))
            self.caller.location.msg_contents(
                "{you}点燃了{light}。",
                mapping={"light": self.obj},
                from_obj=self.caller,
                exclude=self.caller,
                coast_story=dict(kind="action", event="ignite", audience="room"),
            )
        else:
            self.caller.msg(f"{self.obj.key}还在燃烧。", coast_story=dict(kind="narration", event="light"))


class CmdSetLight(CmdSet):
    key = "lightsource_cmdset"
    priority = 3  # 黑暗房间也要能点火

    def at_cmdset_creation(self):
        self.add(CmdLight())


class LightSource(TutorialObject):
    __applabel__ = "tutorial_zh"

    def at_init(self):
        # 临时计时器不跨重载保存，沿用教学世界的处理方式。
        if self.db.is_giving_light:
            self.delete()

    def at_object_creation(self):
        super().at_object_creation()
        self.db.tutorial_info = "将木片点燃就能照明。三分钟后火会自行熄灭。"
        self.db.is_giving_light = False
        self.db.burntime = 180
        self.db.desc = "一小片断木，边缘还挂着几滴黏稠的松脂，正好可以用来引火。"
        self.cmdset.add_default(CmdSetLight, persistent=True)

    def _burnout(self):
        self.db.is_giving_light = False
        holder = self.location
        if holder:
            room = holder.location or holder
            if room == holder:
                room.msg_contents(f"地上的{self.key}闪烁了两下，熄灭了。",
                                  coast_story=dict(kind="environment", event="burnout", audience="room"))
            else:
                room.msg_contents(
                    "{holder}手中的火光闪了闪，熄灭了。",
                    mapping={"holder": holder},
                    exclude=holder,
                    coast_story=dict(kind="environment", event="burnout", audience="room"),
                )
                holder.msg(f"你手中的{self.key}闪烁了两下，熄灭了。",
                           coast_story=dict(kind="environment", event="burnout"))
            if hasattr(room, "check_light_state"):
                room.check_light_state()
        self.delete()

    def light(self):
        if self.db.is_giving_light:
            return False
        self.db.is_giving_light = True
        if self.location:
            room = self.location.location or self.location
            if hasattr(room, "check_light_state"):
                room.check_light_state()
        self.deferred = delay(self.db.burntime, self._burnout)
        return True


# 英文键是原有存档的一部分。每对树根沿同一根轴移动，边缘只能容纳一根。
ROOT_NAMES = {
    "red": "泛着|r红色|n的竖根",
    "blue": "开着|b蓝花|n的粗竖根",
    "yellow": "开着|y黄花|n的细横根",
    "green": "缠着|g绿草|n的横根",
}
ROOT_PAIRS = {"red": "blue", "blue": "red", "yellow": "green", "green": "yellow"}
DIRECTIONS = {"left": "左", "right": "右", "up": "上", "down": "下"}
COLORS = {"红": "red", "蓝": "blue", "黄": "yellow", "绿": "green"}


class CmdShiftRoot(_ItemCommand):
    """移动 红根 左

    也可以写「移红根向左」。红根、蓝根只能左右移动，黄根、绿根只能上下移动。
    移动后用「看 墙」查看各条树根的位置。
    """

    key = "shift"
    aliases = ["shiftroot", "push", "pull", "move", "移动", "移", "挪动", "挪", "推", "拉"]
    locks = "cmd:locattr(is_lit)"

    def parse(self):
        # 支持「移动 蓝色树根 向左」「移蓝根左」和原来的 shift blue root left。
        args = re.sub(r"(?:树根|根|色|花|往|向|边|\broot\b)", " ", self.args.lower()).strip()
        self.arglist = args.split()

    def func(self):
        if len(self.arglist) != 2:
            send_hint(self.caller, "想往哪边挪哪条树根？试试 |w移动 红根 左|n。", "移动 红根 左")
            return
        color, direction = self.arglist
        color = COLORS.get(color, color)
        direction = DIRECTIONS.get(direction, direction)
        if color not in ROOT_PAIRS:
            self.caller.msg("墙上只有红、蓝、黄、绿四条树根。",
                            coast_story=dict(kind="result", event="shift_root", outcome="failure"))
            return
        vertical = color in ("red", "blue")
        low, high = ("左", "右") if vertical else ("上", "下")
        if direction not in (low, high):
            self.caller.msg(f"这条树根只能向{low}或向{high}移动。",
                            coast_story=dict(kind="result", event="shift_root", outcome="failure"))
            return
        positions = dict(self.obj.db.root_pos)
        delta = -1 if direction == low else 1
        new = positions[color] + delta
        if new not in (-1, 0, 1):
            self.caller.msg(f"这条树根已经抵住了墙的{direction}边，挪不动了。",
                            coast_story=dict(kind="result", event="shift_root", outcome="failure"))
            return
        positions[color] = new
        self.caller.msg(f"你把{ROOT_NAMES[color]}向{direction}挪了挪。",
                        coast_story=dict(kind="result", event="shift_root", outcome="success"))
        other = ROOT_PAIRS[color]
        if new and new == positions[other]:
            positions[other] = 0
            self.caller.msg(f"{ROOT_NAMES[other]}被挤回了墙中央。", coast_story=dict(kind="result", event="root_reset"))
        self.obj.db.root_pos = positions
        self.obj.db.button_exposed = 0 not in positions.values()
        if self.obj.db.button_exposed:
            send_hint(self.caller, "树根终于让开了。正中露出一枚方形按钮，试试 |w按按钮|n。", "按按钮",
                      coast_story=dict(kind="result", event="button_exposed", outcome="success"))


class CmdPressButton(_ItemCommand):
    """按按钮

    墙中央的按钮露出来后，按下它打开密道。
    """

    key = "press"
    aliases = ["press button", "button", "push button", "按按钮", "按下按钮", "按下", "按", "按钮"]
    locks = "cmd:objattr(button_exposed) and objlocattr(is_lit)"

    def func(self):
        if self.obj.db.exit_open:
            send_hint(self.caller, "按钮已经没入石墙，快从|w密道|n离开！", "密道")
            return
        if not self.obj.open_wall():
            self.caller.msg("你用力按了下去，石墙后面却只有更多的石头……",
                            coast_story=dict(kind="result", event="press_button", outcome="failure"))
            return
        send_hint(
            self.caller,
            "你摸准凹处，用力一按。片刻的寂静后，石墙在轰鸣声中向旁边滑开，碎石簌簌落下。"
            "一条|w密道|n露了出来。趁门还没关，输入 |w密道|n 钻进去！",
            "密道",
            coast_story=dict(kind="result", event="press_button", outcome="success"),
        )
        self.caller.location.msg_contents(
            "{you}按下墙上的按钮，石墙轰然滑开，露出一条|w密道|n。",
            from_obj=self.caller,
            exclude=self.caller,
            coast_story=dict(kind="action", event="press_button", audience="room"),
        )


class CmdSetCrumblingWall(CmdSet):
    key = "crumblingwall_cmdset"
    priority = 2

    def at_cmdset_creation(self):
        self.add(CmdShiftRoot())
        self.add(CmdPressButton())


class CrumblingWall(TutorialObject, DefaultExit):
    __applabel__ = "tutorial_zh"

    def at_init(self):
        # 关门计时器不会跨重载保留。未开门时保留玩家已摆好的树根。
        if self.db.exit_open:
            self.reset()

    def at_object_creation(self):
        super().at_object_creation()
        self.aliases.add(
            [
                "secret passage",
                "passage",
                "crack",
                "opening",
                "secret",
                "密道",
                "暗门",
                "裂缝",
                "墙",
            ]
        )
        self.db.root_pos = dict.fromkeys(ROOT_NAMES, 0)
        self.db.button_exposed = False
        self.db.exit_open = False
        self.db.destination = "#2"
        self.destination = None
        self.locks.add("cmd:locattr(is_lit);traverse:objattr(exit_open)")
        self.cmdset.add(CmdSetCrumblingWall, persistent=True)

    def open_wall(self):
        targets = search.search_object(self.db.destination)
        if not targets:
            return False
        self.destination = targets[0]
        self.db.exit_open = True
        self.deferred = delay(45, self.reset)
        return True

    def _translate_position(self, root, ipos):
        if root in ("red", "blue"):
            where = ("左侧", "正中", "右侧")[ipos + 1]
        else:
            where = ("上沿", "正中", "下沿")[ipos + 1]
        return f"{ROOT_NAMES[root]}贴在墙的|w{where}|n。"

    def return_appearance(self, caller, **kwargs):
        if self.db.exit_open:
            self.db.desc = "树根间裂开了一道窄缝，正好够一人侧身挤过。冷风飕飕地从|w密道|n吹来。"
        elif self.db.button_exposed:
            self.db.desc = "你拨开树根，墙中央露出一处方形凹痕。四周的石皮已经剥落，隐约看得出这是一枚按钮。试试 |w按按钮|n。"
        else:
            self.db.desc = (
                "老墙的石缝间钻出许多树根，有些还开着细小的花。几条粗根在墙上纵横交错，挡住了墙面。"
                "试着把树根挪开，例如 |w移动 红根 左|n。\n\n"
                + "\n".join(
                    self._translate_position(root, pos) for root, pos in self.db.root_pos.items()
                )
            )
        return super().return_appearance(caller, **kwargs)

    def at_post_traverse(self, traverser, source_location, **kwargs):
        # 通行后立即复位，避免旧的关门计时器打断下一位旅人的解谜。
        timer = getattr(self, "deferred", None)
        if timer and timer.active():
            timer.cancel()
        self.reset()

    def at_failed_traverse(self, traverser, **kwargs):
        traverser.msg(f"你用力推了推{self.key}，石墙纹丝不动。",
                      coast_story=dict(kind="result", event="passage", outcome="failure"))

    def reset(self):
        if self.location and self.db.exit_open:
            self.location.msg_contents("暗门猛地合拢，树根垂落下来，重新遮住了石墙。",
                                       coast_story=dict(kind="environment", event="wall_close", audience="room"))
        self.db.button_exposed = False
        self.db.exit_open = False
        self.destination = None
        self.db.root_pos = random.choice(
            [
                {"yellow": 1, "green": 0, "red": 0, "blue": 0},
                {"yellow": 0, "green": 0, "red": 0, "blue": 0},
                {"yellow": 0, "green": 1, "red": -1, "blue": 0},
                {"yellow": 1, "green": 0, "red": 0, "blue": 0},
                {"yellow": 0, "green": 0, "red": 0, "blue": 1},
            ]
        )


class CmdAttack(_ItemCommand):
    """攻击 幽灵

    「劈砍 幽灵」容易命中，也可以输入「攻击 幽灵」。
    「刺击 幽灵」较难命中，命中时伤害加倍。
    输入「格挡」举起武器，降低敌人击中你的几率。
    """

    key = "attack"
    locks = "cmd:holds()"
    aliases = [
        "hit",
        "kill",
        "fight",
        "thrust",
        "pierce",
        "stab",
        "slash",
        "chop",
        "bash",
        "parry",
        "defend",
        "攻击",
        "打",
        "战斗",
        "突刺",
        "刺击",
        "刺",
        "猛刺",
        "劈砍",
        "劈",
        "砍",
        "斩",
        "挥砍",
        "格挡",
        "防御",
        "招架",
    ]

    def func(self):
        user = self.caller
        cmd = self.cmdstring
        if cmd in ("parry", "defend", "格挡", "防御", "招架"):
            user.db.combat_parry_mode = True
            user.msg("你举起武器，屏息凝神，准备挡下对手的攻击。", coast_story=dict(kind="action", event="guard"))
            user.location.msg_contents("{you}摆出了防御的架势。", from_obj=user, exclude=user,
                                       coast_story=dict(kind="action", event="guard", audience="room"))
            return
        name = self.args.strip()
        if not name:
            send_hint(user, "你要怎样应战？试试 |w刺击 幽灵|n、|w劈砍 幽灵|n 或 |w格挡|n。",
                      "刺击 幽灵", "劈砍 幽灵", "格挡")
            return
        target = user.search(name, location=user.location)
        if not target:
            return

        # 同时带着客栈的旧兵器和墓中取得的魔法武器时优先使用后者。
        weapon = next(
            (item for item in user.contents if isinstance(item, TutorialWeapon) and item.db.magic),
            self.obj,
        )
        thrust = cmd in ("thrust", "pierce", "stab", "突刺", "刺击", "刺", "猛刺")
        hit = float(weapon.db.hit) * (0.7 if thrust else 1)
        damage = weapon.db.damage * (2 if thrust else 1)
        user.db.combat_parry_mode = False
        if target.db.combat_parry_mode:
            target.msg("|G你举起武器，试着挡开这一击。|n", coast_story=dict(kind="action", event="parry"))
            hit *= 0.5

        verb = "刺向" if thrust else "劈向"
        landed = random.random() <= hit
        # Contact and damage are separate results. A hit may still be resisted.
        strike = dict(kind="result", event="thrust" if thrust else "slash",
                      outcome="success" if landed else "failure")
        user.msg(
            f"你用{weapon.key}{verb}{target.get_display_name(user)}，"
            + ("|g击中了！|n" if landed else "|r打空了。|n"),
            coast_story=strike,
        )
        target.msg(
            f"{user.get_display_name(target)}用{weapon.key}{verb}你，"
            + ("|r你被击中了！|n" if landed else "|g你躲开了。|n"),
            coast_story=dict(kind="result", event="dodge", outcome="failure" if landed else "success"),
        )
        user.location.msg_contents(
            "{you}用{weapon}" + verb + "{enemy}，" + ("击中了！" if landed else "打空了。"),
            from_obj=user,
            mapping={"weapon": weapon, "enemy": target},
            exclude=[user, target],
            coast_story=dict(strike, audience="room"),
        )
        if not landed:
            return
        if hasattr(target, "at_hit"):
            target.at_hit(weapon, user, damage)
        elif target.db.health:
            target.db.health -= damage
        else:
            user.msg("这一击似乎没有起到什么作用。", coast_story=dict(kind="result", event="damage", outcome="failure"))


class CmdSetWeapon(CmdSet):
    duplicates = False

    def at_cmdset_creation(self):
        self.add(CmdAttack())


class TutorialWeapon(TutorialObject):
    __applabel__ = "tutorial_zh"

    def at_object_creation(self):
        super().at_object_creation()
        self.db.hit = 0.4
        self.db.parry = 0.8
        self.db.damage = 1.0
        self.db.magic = False
        self.db.tutorial_info = "带上武器后可以刺击、劈砍或格挡。刺击的伤害更高，劈砍更容易命中。"
        self.cmdset.add_default(CmdSetWeapon, persistent=True)

    def reset(self):
        if self.location and self.location.has_account and self.home == self.location:
            self.location.msg(f"{self.key}渐渐化为虚无，像从未存在过一样……",
                              coast_story=dict(kind="narration", event="weapon_fade"))
            self.delete()
        else:
            self.location = self.home


# 武器架和已有存档都使用英文原型键。中文名称仅作显示和检索用。
WEAPON_PROTOTYPES = {
    "weapon": {
        "typeclass": "world.tutorial.objects.TutorialWeapon",
        "key": "兵刃",
        "aliases": ["weapon", "武器"],
        "hit": 0.2,
        "parry": 0.2,
        "damage": 1.0,
        "magic": False,
        "desc": "一把普普通通的兵刃。",
    },
    "knife": {
        "prototype_parent": "weapon",
        "key": "生锈的菜刀",
        "aliases": ["菜刀", "刀", "厨房刀", "kitchen knife", "knife", "sword"],
        "desc": "刀面上爬满了锈斑。好歹比赤手空拳强些。",
        "damage": 3,
    },
    "dagger": {
        "prototype_parent": "knife",
        "key": "锈蚀的匕首",
        "aliases": ["匕首", "短刀", "rusty dagger", "knife", "dagger"],
        "desc": "一把木柄双刃匕首，刃口崩了好几道缺。",
        "hit": 0.25,
    },
    "sword": {
        "prototype_parent": "weapon",
        "key": "生锈的短剑",
        "aliases": ["短剑", "剑", "锈剑", "rusty sword", "sword"],
        "desc": "一把锈迹斑斑的短剑。剑柄上缠着的皮条沾满了油渍。",
        "hit": 0.3,
        "damage": 5,
        "parry": 0.5,
    },
    "club": {
        "prototype_parent": "weapon",
        "key": "粗木棒",
        "aliases": ["木棒", "棍", "棍棒", "棒", "club"],
        "desc": "沉甸甸的木棒，看着像一截刚折下来的粗树枝。",
        "hit": 0.4,
        "damage": 6,
        "parry": 0.2,
    },
    "axe": {
        "prototype_parent": "weapon",
        "key": "伐木斧",
        "aliases": ["斧头", "斧", "axe"],
        "desc": "一柄伐木人用的斧头，斧刃磨得雪亮。",
        "hit": 0.4,
        "damage": 6,
        "parry": 0.2,
    },
    "ornate longsword": {
        "prototype_parent": "sword",
        "key": "雕花长剑",
        "aliases": ["长剑", "雕花剑", "ornate longsword", "longsword"],
        "desc": "一把做工精良的长剑。剑柄上刻着一道道回旋的花纹。",
        "hit": 0.5,
        "magic": True,
        "damage": 5,
    },
    "warhammer": {
        "prototype_parent": "club",
        "key": "白银战锤",
        "aliases": ["战锤", "银锤", "锤", "silver warhammer", "hammer", "warhammer", "war"],
        "desc": "硕大的锤头上镶着银饰。只要抡得准，这一锤就能把敌人砸个粉碎。",
        "hit": 0.4,
        "magic": True,
        "damage": 8,
    },
    "rune axe": {
        "prototype_parent": "axe",
        "key": "符文斧",
        "aliases": ["战斧", "斧", "runeaxe", "rune axe", "axe"],
        "desc": "明灭不定的符文沿着斧刃游走。",
        "hit": 0.4,
        "magic": True,
        "damage": 6,
    },
    "thruning": {
        "prototype_parent": "ornate longsword",
        "key": "雷鸣阔剑",
        "aliases": ["雷鸣", "阔剑", "broadsword named thruning", "thruning", "broadsword"],
        "desc": "沉重的阔剑上刻着「雷鸣」二字。落到行家手里，想必威力惊人。",
        "hit": 0.6,
        "parry": 0.6,
        "damage": 7,
    },
    "slayer waraxe": {
        "prototype_parent": "rune axe",
        "key": "屠戮战斧",
        "aliases": ["屠戮", "战斧", "双刃斧", "slayer waraxe", "waraxe", "war", "slayer"],
        "desc": "巨大的双刃斧上刻着「屠戮」二字。斧背上还有几行你读不懂的古老符文。",
        "hit": 0.7,
        "damage": 8,
    },
    "ghostblade": {
        "prototype_parent": "ornate longsword",
        "key": "幽魂之刃",
        "aliases": ["幽魂剑", "幽魂", "巨剑", "the ghostblade", "ghostblade", "blade", "ghost"],
        "desc": "巨剑几乎和你一样高，握在手中却轻若无物，仿佛只是一道虚影。",
        "hit": 0.9,
        "parry": 0.8,
        "damage": 10,
    },
    "hawkblade": {
        "prototype_parent": "ghostblade",
        "key": "鹰翼之刃",
        "aliases": ["鹰翼", "鹰剑", "the hawkblade", "hawkblade", "hawk", "blade"],
        "desc": "一位逝去多年的女英雄曾佩带此剑。鹰形剑柄栩栩如生，仿佛下一刻就会振翅而起。",
        "hit": 0.85,
        "parry": 0.7,
        "damage": 11,
    },
}


class CmdGetWeapon(_ItemCommand):
    """取武器

    从眼前的武器桶或石棺里取出一件武器。每处只能取一次。
    """

    key = "get weapon"
    aliases = [
        "取武器",
        "拿武器",
        "取 武器",
        "拿 武器",
        "领取武器",
        "取出武器",
        "拿起武器",
        "获取武器",
        "取兵器",
    ]

    def func(self):
        self.obj.produce_weapon(self.caller)


class CmdSetWeaponRack(CmdSet):
    key = "weaponrack_cmdset"

    def at_cmdset_creation(self):
        self.add(CmdGetWeapon())


class TutorialWeaponRack(TutorialObject):
    __applabel__ = "tutorial_zh"

    def at_object_creation(self):
        super().at_object_creation()
        self.cmdset.add_default(CmdSetWeaponRack, persistent=True)
        self.db.rack_id = "weaponrack_1"
        self.db.get_weapon_msg = (
            "你找到了一件武器，|c%s|n。带着它就可以使用以下招式。\n"
            "  |w刺击 幽灵|n  伤害更高，但不易命中。\n"
            "  |w劈砍 幽灵|n  容易命中，伤害稍低。\n"
            "  |w格挡|n  举起武器，抵御来袭的攻击。"
        )
        self.db.no_more_weapons_msg = "再没有什么趁手的东西了。"
        self.db.available_weapons = ["knife", "dagger", "sword", "club"]

    def produce_weapon(self, caller):
        rack_id = self.db.rack_id
        if caller.tags.get(rack_id, category="tutorial_world"):
            line = self.db.no_more_weapons_msg
            caller.msg(line, coast_story=item_refusal(self, line, "weapon"))
            return
        key = random.choice(self.db.available_weapons)
        weapon = spawn(WEAPON_PROTOTYPES[key], prototype_parents=WEAPON_PROTOTYPES)[0]
        caller.tags.add(rack_id, category="tutorial_world")
        weapon.location = caller
        caller.msg(self.db.get_weapon_msg % weapon.key,
                   coast_story=dict(kind="result", event="weapon", outcome="success"))
