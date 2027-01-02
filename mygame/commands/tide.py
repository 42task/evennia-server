"""Optional side story, using the same actions with or without a display."""

from commands.command import Command
from world.tide_words import ACTIONS, TARGETED


class CmdTide(Command):
    """说「听海图」回想线索。输入「帮助 海图」了解旅人间的分享。"""

    key = "听海图"
    aliases = [word for word in ACTIONS if word != "听海图"] + list(TARGETED) + ["重听海图"]
    arg_regex = r"\s|$"

    def func(self):
        from world.tide_service import act

        target = self.args.strip()
        if self.cmdname in TARGETED:
            if not target:
                self.msg(f"请指明同地旅人的名字，例如「{self.cmdname} 小舟」。")
                return
            act(self.caller, TARGETED[self.cmdname], target)
        elif target:
            self.msg("没听清。说「听海图」，听听现在能做什么。")
        elif self.cmdname == "重听海图":
            act(self.caller, "replay")
        else:
            act(self.caller, ACTIONS[self.cmdname])
