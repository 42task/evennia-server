"""Talk only to opted-in NPCs, never forward ordinary player chat."""

import re

from commands.command import Command
from world.dialogue import DeepSeekDialogue


class CmdInnkeeper(Command):
    """
    输入「对话」列出可交流的角色。掌柜可以传音，其他角色需在附近。

    掌柜 今晚还有空房吗？
    对话 幽灵 你在守护什么？
    幽灵 清空记忆
    """

    key = "talk"
    aliases = ["对话", "掌柜", "幽灵"]
    arg_regex = r"(?:\s|$)"

    def func(self):
        from typeclasses.ai_npc import ensure_innkeeper

        caller = self.caller
        speech = self.args.strip()
        if self.cmdstring in ("掌柜", "幽灵"):
            target = self.cmdstring
        else:
            parts = re.split(r"[\s=＝，,：:]+", speech, maxsplit=1)
            target, speech = parts if len(parts) == 2 else (speech, "")

        # Inspect only objects that explicitly implement the NPC dialogue mixin.
        nearby = [
            obj for obj in (caller.location.contents if caller.location else [])
            if isinstance(obj, DeepSeekDialogue) and obj.can_talk_to(caller)
        ]
        if not target:
            names = [obj.key for obj in nearby if obj.key != "掌柜"]
            self.msg(
                "可对话　" + "、".join(["掌柜（可传音）", *names])
                + "\n输入「对话 名字 内容」私聊。交谈不会暂停战斗。"
                + "\n开启智能对话时，你的提问、所在地点和与该角色最近六轮对话会发给潮汐神谕的云端服务。"
            )
            return

        name = target.casefold()
        if name in ("掌柜", "老板", "innkeeper"):
            npc = ensure_innkeeper(caller.location)
            if npc is None:
                self.msg("还没找到临河客栈，请确认已加载教学世界。")
                return
        else:
            matches = [
                obj for obj in nearby
                if name in {alias.casefold() for alias in (obj.key, *obj.aliases.all())}
            ]
            if len(matches) != 1:
                self.msg("这里没有这个交谈对象。输入「对话」查看附近的人物。" if not matches
                         else "这里有多个同名角色，请用不同的别名指定交谈对象。")
                return
            npc = matches[0]

        if not speech:
            self.msg(f"输入「对话 {npc.key} 你好」私聊，或「对话 {npc.key} 清空记忆」。")
            return
        npc.at_talked_to(speech, caller)
