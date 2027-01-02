"""Localize remaining fixed messages in Evennia's non-gettext player commands."""

import json
import re

from evennia.server.serversession import ServerSession as BaseServerSession
from twisted.internet import reactor

from world.story_metadata import annotate
from mini.rooms import ROOM_LIMIT, allowed_glasses_command, glasses_room


MESSAGES = {
    "Usage (without <>): connect <name> <password>": "登录格式　登录 账号 密码",
    "You have no location to look at!": "你还没有进入任何地点。",
    "You have no home!": "你还没有设置归宿。",
    "You are already home!": "你已经到家了。",
    "There's no place like home ...": "还是家里好……",
    "What do you want to do?": "你想做什么动作？",
    "Say what?": "你想说什么？比如「说 你好」。",
    "Usage: whisper <character> = <message>": "耳语格式　耳语 人物 = 内容",
    "Usage: give <inventory object> = <target>": "给予格式　给 物品 = 人物",
    "You must add a description.": "请输入一段自我介绍。",
    "You set your description.": "已更新你的自我介绍。",
    "You currently have no ability to look around.": "现在还无法观察四周。",
    "You are already OOC.": "你已经离开了角色。输入「返回角色」继续。",
    "|GYou go OOC.|n": "|G你暂时离开了角色。|n",
    "You are out-of-character (OOC).\nUse |wic|n to get back into the game.": "输入 |w返回角色|n 继续游戏。",
    "Usage: ic <character>": "请输入「选择角色 角色名」。",
    "That is not a valid character choice.": "没有找到可以扮演的这个角色。",
    "Usage: charcreate <charname> [= description]": "输入「创建角色 名字」，也可以在名字后加「= 描述」。",
    "Usage: chardelete <charactername>": "请输入「删除角色 角色名」。",
    "You have no such character to delete.": "没有这个角色。",
    "Deletion was aborted.": "已取消删除。",
    "You do not have permission to delete this character.": "你无权删除该角色。",
    "Password changed.": "密码已经修改。",
    "Usage: password <oldpass> = <newpass>": "修改格式　修改密码 原密码 = 新密码",
    "The specified old password isn't correct.": "原密码不正确。",
    "|RQuitting|n. Hope to see you again, soon.": "即将退出，愿你下次旅途顺利。",
    "|RQuitting|n all sessions. Hope to see you soon again.": "即将断开全部连接，愿你下次旅途顺利。",
    "|RQuitting|n. One session is still connected.": "已退出，另有一个连接在线。",
    "Screenreader mode turned |won|n.": "已开启读屏模式。",
    "Screenreader mode turned |woff|n.": "已关闭读屏模式。",
    "You see nothing special.": "看起来没有什么特别之处。",
    "No nicks defined.": "尚未设置别名。",
    "Cleared all nicks.": "已清空别名。",
    "Usage: nick[/switches] nickname = [realname]": "输入「别名 简称 = 完整指令」。",
    "Usage: color ansi || xterm256 || truecolor": "请指定颜色模式，例如「颜色 基础」。",
    "No custom encoding was set.": "尚未自定义文字编码。",
    "No encodings found.": "找不到可用的文字编码。",
    "Usage: option [name = [value]]": "请输入「设置 选项名 = 值」。",
    "Server is restarting ...": "游戏正在重启……",
    "Server is reloading ...": "游戏正在重新加载……",
    "... Server restarted.": "游戏已重启。",
    "... Server reloaded.": "游戏已重新加载。",
}

# Match complete system lines only. Player speech, chat history and data packets pass through.
PATTERNS = [
    (re.compile(pattern, re.DOTALL), replacement)
    for pattern, replacement in [
        (r"Already using normal Account permissions \(.*\)\.", "当前已使用正常权限。"),
        (r"Account permissions \(.*\) restored\.", "账号权限已恢复。"),
        (r"Already quelling Account .* permissions\.", "当前已按角色权限行动。"),
        (r"Quelling (?:to current puppet's|Account) .*", "已按角色权限行动。输入「恢复权限」可恢复。"),
        (r"You give (.+) to (.+)\.", r"你把\1交给了\2。"),
        (r"(.+) gives you (.+)\.", r"\1给了你\2。"),
        (r"You keep (.+) to yourself\.", r"你把\1留给了自己。"),
        (r"You could not give that to (.+)\.", r"没能把物品交给\1。"),
        (r"Created new character (.+?)\. Use .*", r"已创建角色「\1」。输入「选择角色 \1」即可进入。"),
        (r"Default encoding: \|g(.+?)\|n \(change with .*", r"当前文字编码　\1。输入「编码 编码名」可以更改。"),
        (r"Your custom text encoding .* was cleared\.", "已恢复默认文字编码。"),
        (r"Your custom text encoding was changed from .* to '\|w(.+?)\|n'\.", r"文字编码已更新为 \1。"),
        (r"\|rThe encoding .* is invalid\. Keeping the previous encoding .*", "无法识别该编码，已保留原设置。"),
        (r"Character '(.+)' was permanently deleted\.", r"角色「\1」已删除。"),
        (r"\|RQuitting\|n\. (\d+) sessions are still connected\.", r"已退出，另有\1个连接在线。"),
    ]
]


def localize(text):
    if not isinstance(text, str):
        return text
    line = text.strip()
    if line in MESSAGES:
        return MESSAGES[line]
    for pattern, replacement in PATTERNS:
        if match := pattern.fullmatch(line):
            return match.expand(replacement)
    return text


class ServerSession(BaseServerSession):
    _room_timer = None
    _last_room = None
    coast_story_v = 0
    coast_links = False
    lobby_profile = None

    def at_login(self, account):
        self.coast_story_v = 0
        self.coast_links = False
        profile, self.lobby_profile = self.lobby_profile, None
        super().at_login(account)
        if profile and self.protocol_key == "websocket":
            from mini.accounts import apply_lobby_profile

            apply_lobby_profile(account, account.db._last_puppet, profile)

    def at_sync(self):
        super().at_sync()
        # Only the private Portal protocol can set these session properties.
        # Wait until portal_connect has inserted this session into the handler.
        if self.protocol_key in ("wechat-mini", "rokid-glasses") and not self.logged_in:
            reactor.callLater(0, self._join_mini)
        elif self.protocol_key == "rokid-glasses" and self._room_timer is None:
            # Reattach after a Server reload without logging the player in again.
            self._room_timer = reactor.callLater(0, self._publish_room)

    def _join_mini(self):
        if self.logged_in or self.sessionhandler.get(self.sessid) is not self:
            return
        try:
            from mini.accounts import login_mini

            # Consume the optional lobby choice before login syncs this
            # session back to the Portal. It never identifies the player.
            traveler = self.server_data.pop("traveler", None)
            if self.protocol_key == "rokid-glasses" and traveler is not None:
                login_mini(self, self.suid, traveler=traveler)
            else:
                login_mini(self, self.suid)
            self.data_out(mini_ready="ok")
            if self.protocol_key == "rokid-glasses":
                self._publish_room()
        except Exception as exc:
            from evennia.utils import logger

            logger.log_err(f"Mini login failed ({type(exc).__name__})")
            self.sessionhandler.disconnect(self)

    def _publish_room(self):
        self._room_timer = None
        if (self.protocol_key != "rokid-glasses" or not self.logged_in
                or self.sessionhandler.get(self.sessid) is not self):
            return
        if not self.puppet:
            self.sessionhandler.disconnect(self)
            return
        try:
            from world.coast_board import add_line_info
            from world.endings import add_to_snapshot
            from world.tide_service import add_voice_actions

            room = glasses_room(self.puppet)
            if self.account and self.account == self.puppet.account:
                if room["players"] is not None:
                    add_line_info(self.puppet.location, room)
                add_to_snapshot(self.puppet, room)
                add_voice_actions(self.puppet, room)
            packet = json.dumps(room, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            if len(packet.encode("utf-8")) > ROOM_LIMIT:
                # An unusually crowded room can exceed the Portal limit. Keep
                # the complete original roster and actions ahead of optional art.
                room.pop("profiles", None)
                packet = json.dumps(room, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            if packet != self._last_room:
                self.data_out(glasses_room=packet)
                self._last_room = packet
        except Exception as exc:
            # Do not retain or log a stale player list on an invalid session.
            from evennia.utils import logger

            logger.log_err(f"Glasses room unavailable ({type(exc).__name__})")
            self.sessionhandler.disconnect(self)
            return
        self._room_timer = reactor.callLater(2, self._publish_room)

    def at_disconnect(self, reason=None):
        self.lobby_profile = None
        self.coast_story_v = 0
        self.coast_links = False
        if self._room_timer is not None and self._room_timer.active():
            self._room_timer.cancel()
        self._room_timer = self._last_room = None
        super().at_disconnect(reason)

    def data_in(self, **kwargs):
        if self.protocol_key != "rokid-glasses":
            return super().data_in(**kwargs)
        # The normal text handler expands saved account aliases before dispatch.
        # Use the same command parser and locks, but keep the exact approved input.
        from evennia.commands.cmdhandler import cmdhandler

        packet = kwargs.get("text")
        if not self.get_puppet() or not isinstance(packet, (tuple, list)) or not packet:
            return
        args = packet[0]
        if not isinstance(args, (tuple, list)) or len(args) != 1 or not allowed_glasses_command(args[0]):
            return
        cmdhandler(self, args[0], callertype="session", session=self)
        # A client pauses its voice link before moving. Even a blocked exit
        # needs a fresh room confirmation so it can resume the right channel.
        self._last_room = None
        self.update_session_counters()

    def data_out(self, **kwargs):
        # Object.msg forwards all extra kwargs as independent wire commands.
        # Consume the internal hint even for clients which did not opt in.
        source = kwargs.pop("coast_story", None)
        if (self.coast_story_v == 1 and self.protocol_key == "websocket"
                and (kwargs.get("options") or {}).get("tide_hint")):
            return  # This client adds its own clue to the original observation.
        value = kwargs.get("text")
        if isinstance(value, (tuple, list)) and value:
            kwargs["text"] = (localize(value[0]), *value[1:])
        elif isinstance(value, str):
            kwargs["text"] = localize(value)
        if (self.coast_story_v == 1 and self.protocol_key == "websocket"
                and self.logged_in and self.puppet and self.account == self.puppet.account):
            for key in ("text", "prompt"):
                if key in kwargs:
                    kwargs[key] = annotate(kwargs[key], source)
        super().data_out(**kwargs)
