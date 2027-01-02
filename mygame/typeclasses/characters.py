"""
Characters

Characters are (by default) Objects setup to be puppeted by Accounts.
They are what you "see" in game. The Character class in this module
is setup to be the "default" character type created by the default
creation commands.

"""

from evennia.objects.objects import DefaultCharacter
from world.story_metadata import player_source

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

    def msg(self, text=None, from_obj=None, session=None, options=None, **kwargs):
        # Evennia consumes from_obj in msg(). Capture the visible actor here,
        # before it disappears, for both the sender's echo and other viewers.
        if (isinstance(from_obj, Character) and "coast_story" not in kwargs
                and isinstance(text, tuple) and len(text) == 2 and isinstance(text[1], dict)):
            mode = text[1].get("type")
            if mode in ("say", "whisper", "pose", "traverse", "move"):
                kwargs["coast_story"] = player_source(mode, from_obj.get_display_name(self))
        return super().msg(text, from_obj=from_obj, session=session, options=options, **kwargs)

    def get_display_desc(self, looker, **kwargs):
        from mini.travelers import display_outfit
        from world import parties

        # Migrated players can have both a generated outfit and their own bio.
        description = super().get_display_desc(looker, **kwargs)
        color = parties.color(parties.party_id(self)) or self.db.storm_color
        if appearance := self.db.storm_appearance:
            return f"{display_outfit(appearance, self.db.storm_avatar, color)}\n{description}"
        return display_outfit(description, self.db.storm_avatar, color)

    def at_look(self, target, **kwargs):
        from world.lines import place

        text = super().at_look(target, **kwargs)
        if target == self.location and (where := place(target)):
            text += f"\n|c{where.label}|n　输入「分线」查看详情。"
        return text

    def move_to(self, destination, quiet=False, emit_to_obj=None, use_destination=True,
                to_none=False, move_hooks=True, move_type="move", **kwargs):
        from world import atlas, lines, parties

        source = lines.place(self.location)
        if destination and use_destination and destination.destination:
            destination = destination.destination
        if destination:
            destination = lines.destination(self, destination, move_type)
        if source and source.region == "party":
            target = lines.place(destination)
            if not target or target.key != source.key:
                lines.return_drops(source.key, self)
        moved = super().move_to(
            destination, quiet=quiet, emit_to_obj=emit_to_obj, use_destination=use_destination,
            to_none=to_none, move_hooks=move_hooks, move_type=move_type, **kwargs,
        )
        if moved:
            # A tomb trigger may have already teleported us with move_hooks=False.
            # Record the actual destination once, even for non-WebSocket players.
            visit = self.ndb.storm_ending_visit
            if visit and self.location != visit[0]:
                self.ndb.storm_ending_visit = None
            atlas.record_arrival(self)
        if source and source.region == "party":
            current = lines.place(self.location)
            if not current or current.key != source.key:
                lines.release_party(parties.party_id(self))
        return moved

    def at_pre_puppet(self, account, session=None, **kwargs):
        from mini.accounts import ensure_profile
        from world.lines import destination

        self.ndb.storm_ending_visit = None
        ensure_profile(account, self)
        # Mini-program characters can be created on the cliff, while returning
        # characters are normally stored off-map with a prelogout location.
        saved = self.location or self.db.prelogout_location or self.home
        if saved and (room := destination(self, saved, "login")) != saved:
            if self.location:
                self.location = room
            else:
                self.db.prelogout_location = room
        super().at_pre_puppet(account, session=session, **kwargs)

    def at_post_move(self, source_location, move_type="move", **kwargs):
        from world.tide_service import leave

        if source_location != self.location:
            leave(self)
        super().at_post_move(source_location, move_type=move_type, **kwargs)

    def at_post_unpuppet(self, account=None, session=None, **kwargs):
        from world import lines, parties

        source = lines.place(self.location)
        super().at_post_unpuppet(account, session=session, **kwargs)
        if not self.sessions.count():
            from world.tide_service import leave

            leave(self)
            self.ndb.tide_last_line = None
        if source and source.region == "party" and not self.location:
            lines.return_drops(source.key, self)
            lines.release_party(parties.party_id(self))

    def at_object_delete(self):
        from world import parties

        if not super().at_object_delete():
            return False
        return parties.leave(self) if parties.party_id(self) else True

    def at_post_puppet(self, **kwargs):
        from world.atlas import record_arrival

        record_arrival(self)
        self.msg(f"\n你以|c{self.get_display_name(self)}|n的身份进入了世界。输入 |w帮助|n 查看指令。")
        if self.db.storm_profile_pending:
            self.msg(f"|w你的身份|n　{self.db.storm_identity}　|w你的形象|n　"
                     f"{self.db.storm_appearance or self.db.desc}")
            del self.db.storm_profile_pending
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
