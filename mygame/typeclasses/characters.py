"""
Characters

Characters are (by default) Objects setup to be puppeted by Accounts.
They are what you "see" in game. The Character class in this module
is setup to be the "default" character type created by the default
creation commands.

"""

from evennia.objects.objects import DefaultCharacter

from .objects import ObjectParent


class Character(ObjectParent, DefaultCharacter):
    """
    The Character just re-implements some of the Object's methods and hooks
    to represent a Character entity in-game.

    See mygame/typeclasses/objects.py for a list of
    properties and methods available on all Object child classes like this.

    """

    default_description = "一位风尘仆仆的旅人，衣角还沾着海边的雨水。"

    def get_display_name(self, looker=None, **kwargs):
        # Display the tutorial names in Chinese without renaming accounts or saves.
        return {"Traveler": "旅人", "Keeper": "守望者"}.get(self.key, self.key)

    def at_post_puppet(self, **kwargs):
        self.msg(f"\n你以|c{self.get_display_name(self)}|n的身份进入了世界。输入 |w帮助|n 查看指令。")
        if self.location:
            if self.location.access(self, "view"):
                self.msg((self.at_look(self.location), {"type": "look"}))
            else:
                self.execute_cmd("look")
            self.location.msg_contents("{you}踏入了这里。", exclude=self, from_obj=self)

    def at_say(self, message, msg_self=None, msg_location=None, receivers=None,
               msg_receivers=None, **kwargs):
        if kwargs.get("whisper"):
            if msg_self is True:
                msg_self = "你悄声对{all_receivers}说：「{speech}」"
            msg_receivers = msg_receivers or "{object}悄声对你说：「{speech}」"
        else:
            if msg_self is True:
                msg_self = "你说：「{speech}」"
            msg_location = msg_location or "{object}说：「{speech}」"
        return super().at_say(message, msg_self=msg_self, msg_location=msg_location,
                              receivers=receivers, msg_receivers=msg_receivers, **kwargs)
