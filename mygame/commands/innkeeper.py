"""Chat privately with the innkeeper from anywhere in the tutorial."""

from commands.command import Command


class CmdInnkeeper(Command):
    """
    和旅店掌柜私聊，身在别处也能传音。

    掌柜 今晚还有空房吗？
    掌柜 我叫阿舟，去旅店怎么走？
    掌柜 清空记忆

    对话由 深度求索 生成。最近六轮按角色临时保存，重载后清空。
    """

    key = "talk"
    aliases = ["掌柜"]
    arg_regex = r"(?:\s|$)"

    def func(self):
        from typeclasses.ai_npc import ensure_innkeeper

        speech = self.args.strip()
        if self.cmdstring != "掌柜":
            target, _, speech = speech.partition(" ")
            if target.lower() not in ("掌柜", "老板", "innkeeper"):
                self.caller.msg("试试「掌柜 今晚还有空房吗？」")
                return
            speech = speech.lstrip(" =")
        if not speech:
            self.caller.msg(
                "掌柜在临河客栈，随处可传音。试试 |w掌柜 我怎么去你店里？|n\n"
                "对话由 深度求索 生成。输入 |w掌柜 清空记忆|n 清空本地记忆。"
            )
            return
        npc = ensure_innkeeper()
        if npc is None:
            self.caller.msg("还没找到临河客栈，请确认已加载教学世界。")
            return
        npc.at_talked_to(speech, self.caller)
