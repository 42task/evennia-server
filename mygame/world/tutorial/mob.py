"""幽灵沿用 Evennia 教学世界的巡逻、追击、战斗与复活逻辑。

Original tutorial world by Griatch. See LICENSE.txt in this package.
"""

import random

from evennia import CmdSet, Command, logger, search_object
from evennia.contrib.tutorials.tutorial_world import mob as original

from world.dialogue import DeepSeekDialogue
from world.story_metadata import combat_lines

from .objects import TutorialObject


class CmdMobOnOff(Command):
    """唤醒怪物 幽灵
    停用怪物 幽灵

    供建造者调试教学世界中的怪物。
    """

    key = "mobon"
    aliases = ["moboff", "唤醒怪物", "停用怪物"]
    locks = "cmd:superuser()"
    help_category = "教学世界"

    def func(self):
        if not self.args.strip():
            self.caller.msg("请输入「唤醒怪物 幽灵」或「停用怪物 幽灵」。")
            return
        mob = self.caller.search(self.args.strip())
        if not mob:
            return
        if not isinstance(mob, Mob):
            self.caller.msg("它并非教学世界里的怪物。")
            return
        if self.cmdstring in ("mobon", "唤醒怪物"):
            mob.set_alive()
        else:
            mob.set_dead()


class MobCmdSet(CmdSet):
    def at_cmdset_creation(self):
        self.add(CmdMobOnOff())


class Mob(DeepSeekDialogue, TutorialObject, original.Mob):
    """保持原有怪物的属性和定时器回调名，兼容已创建的幽灵。"""

    __applabel__ = "tutorial_zh"
    story_speaker = "ghost"
    waiting_cue = dict(event="oath", animation="hiss")
    quiet_cue = dict(event="murmur", animation="whisper", emotion="stern")
    reply_event = "spirit"
    persona = (
        "你是雾中的守卫幽灵，永世巡守海崖古堡。你对生者抱有敌意，惜字如金。"
        "你记得守卫的誓言，也见过方尖碑、神殿和墓穴。可以给隐晦线索，"
        "不可揭示谜底。说话不会中断巡逻或攻击，不承诺放行、停战或交出宝物。"
    )
    waiting_line = "雾气低低地嘶鸣，仿佛在拼凑一句古老的誓言……"
    quiet_line = "幽灵在雾中低语：“生者，退下。”"

    def at_object_creation(self):
        super().at_object_creation()
        self.cmdset.remove(original.MobCmdSet)
        self.cmdset.add(MobCmdSet, persistent=True)
        self.db.desc_alive = "它在四周徘徊。"
        self.db.desc_dead = "它倒在地上一动不动。"
        self.db.send_defeated_to = "tut#08"
        self.db.defeat_msg = "你支撑不住，倒在地上。"
        self.db.defeat_msg_room = "%s支撑不住，倒在地上。"
        self.db.weapon_ineffective_msg = "你的武器从对手身上穿了过去，几乎没能伤到它！"
        self.db.death_msg = f"最后一击落下，{self.key}化作一缕轻烟。"
        self.db.hit_msg = f"{self.key}痛苦地扭动着，发出一声惨叫。"
        self.db.irregular_msgs = ["敌人警觉地四下张望。", "敌人换了个架势。"]
        self.db.tutorial_info = "怪物会根据周围的动静切换状态，由定时器驱动巡逻和攻击。"

    def announce_move_from(self, destination, **kwargs):
        if self.location:
            self.location.msg_contents(
                "幽灵卷成一团浓雾，飘向{dest}。", mapping={"dest": destination}, exclude=self,
                coast_story=dict(kind="narration", event="ghost_leave", audience="room"),
            )

    def announce_move_to(self, source_location, **kwargs):
        if self.location:
            self.location.msg_contents("一阵寒气袭来，雾中浮现出幽灵的身影。", exclude=self,
                                       coast_story=dict(kind="narration", event="ghost_arrive", audience="room"))

    def at_hit(self, weapon, attacker, damage):
        from world.endings import mark_victory

        # Evennia removes the ghost from its room on the lethal blow. A
        # respawn or an administrator's moboff must never grant kill credit.
        room = self.location
        with combat_lines(self):
            super().at_hit(weapon, attacker, damage)
        if room and self.db.is_dead:
            mark_victory(attacker, room)

    def do_attack(self, *args, **kwargs):
        """按原版的三刺两砍选招。索敌用存档名，旁观者看到角色的中文显示名。"""
        if random.random() < 0.01 and self.db.irregular_msgs:
            self.location.msg_contents(random.choice(self.db.irregular_msgs),
                                       coast_story=dict(kind="environment", event="mist", audience="room"))
        target = self._find_target(self.location)
        if not target:
            self.start_hunting()
            return
        strike = random.choice(("thrust", "pierce", "stab", "slash", "chop"))
        self.execute_cmd(f"{strike} {target.key}")
        health = target.db.health
        if health is None or health > 0:
            return
        target.msg(self.db.defeat_msg, coast_story=dict(kind="result", event="defeat", outcome="failure"))
        self.location.msg_contents(
            self.db.defeat_msg_room % "{victim}", mapping={"victim": target}, exclude=target,
            coast_story=dict(kind="result", event="defeat", audience="room"),
        )
        destinations = search_object(self.db.send_defeated_to)
        if destinations:
            target.move_to(destinations[0], quiet=True)
        else:
            logger.log_err("未找到战败传送地点。")
