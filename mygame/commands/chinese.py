"""Player-facing help, status, communication and inventory for the tutorial."""

from zoneinfo import ZoneInfo
from django.utils import timezone
from evennia import Command, default_cmds
from evennia.commands.cmdhandler import CMD_NOMATCH
from evennia.utils.utils import make_iter
from commands.social import CmdChannel, CmdPage
from commands.lines import LINE_HELP
from commands.parties import PARTY_HELP
from mini.travelers import COLORS
from world import lines, parties
from world.dialogue import item_refusal


GUIDE = """|c风暴海崖 · 冒险指南|n
|w探索|n　看、看木牌、读木牌、爬树、提示、提示 古井
|w海图|n　到风暴海崖说「听海图」，不用看图也能找回一条海路。帮助 海图
|w行走|n　输入出口名称，或输入 东、西、南、北、上、下
|w随身|n　状态、背包、拿 物品、放下 物品、给 物品 = 人物
|w对话|n　对话、掌柜 你好、幽灵 你在守护什么？、帮助 对话
|w交谈|n　说 你好、动作 挥了挥手、耳语 人物 = 内容
|w交流|n　在线、频道、私信、帮助 频道、帮助 私信
|w同行|n　分线、换线 角色名、邀请 角色名、队伍、帮助 组队
|w偏好|n　设置、样式、颜色、衣色、别名、权限
|w旅途|n　帮助 战斗、帮助 解谜、帮助 掌柜、帮助 账号
|w离开|n　放弃 会结束本次教学。退出游戏 可断开连接。
输入指令后按回车。动词和目标之间可以留空格。"""

TOPICS = {
    "海图 半张海图": "半张海图是一段可选的故事，不影响主线。在风暴海崖、临河客栈内外说「听海图」加入或继续。"
                     "说「放下海图」暂停，线索会保留。"
                     "试着说「看古井」或「读木牌」。拼图时要说出铁链的方向，单说方向仍是走路。"
                     "说「展示拓印」或「展示口诀」，邀请同地旅人接收。"
                     "也可输入「分享拓印 角色名」或「分享口诀 角色名」。接收由对方自己决定。",
    "分线 线路 换线 切线 副本 进副本 进入副本": LINE_HELP,
    "组队 邀请 接受邀请 拒绝邀请 队伍 队聊 离队 解散队伍": PARTY_HELP,
    "频道 channel": CmdChannel.__doc__.strip(),
    "私信 page tell": CmdPage.__doc__.strip(),
    "别名 nick nicks": "输入「别名 背 = 背包」可把指令缩短为一个字。「别名」显示列表，「别名/删除 背」取消该别名。",
    "设置 样式 颜色 权限": "「设置」查看客户端选项，「样式」调整文字样式，「颜色」查看可用色彩。「权限」查看你能做什么。",
    "探索 看 查看 观察 读 阅读 爬 爬树 look read climb": (
        "输入「看」重看场景，「看 木牌」观察外观，「读 木牌」读出文字。"
        "描述里提到的景物有些也能查看，比如「看大海」。遇见老树，可以试试「爬树」。"
    ),
    "帮助 提示 教学 教程 help tutorial": "「提示」介绍当前位置的玩法。「提示 木牌」可以了解附近物件。回到虚空大厅后，还能输入「入门」体验交互教程。",
    "行走 方向 移动方法 出口 开始 开始冒险 begin": "在序章输入「开始」。之后可以输入场景下方列出的出口名，或方位字。桥上每次只走一段。",
    "背包 拿 取 放下 给 物品 行囊 inventory drop get give": "输入「背包」查看物品，输入「看 物品名」细看。「拿 木片」「放下 木片」「给 木片 = 旅人」可以移动物品。",
    "战斗 武器 取武器 攻击 格挡 防御 刺击 劈砍 attack parry": "在武器桶或石棺旁输入「取武器」。持有武器就能「攻击 幽灵」。「劈砍 幽灵」更稳，「刺击 幽灵」更狠。「格挡」可防御下次攻击。",
    "解谜 机关 摸索 点燃 移动 树根 按按钮 密道": "黑暗中可以反复「摸索」。找到木片就「点燃」。看清石墙后，按「移动 红根 左」的格式挪开树根。新发现的机关也可以操作。",
    "状态 生命 位置 status": "输入「状态」查看所在地点、生命值与战斗姿态。「看自己」查看形象，「看 角色名」打量身边的人。",
    "交谈 说 说话 耳语 动作 say whisper pose": "「说 你好」让周围人听见。「耳语 旅人 = 你好」只告诉对方。「动作 微微一笑」让大家看见你的动作。",
    "掌柜 幽灵 传音 对话 talk": (
        "输入「对话」查看能和谁说话。回复只有你能看到。\n"
        "无论身在何处，都能用「掌柜 你好」传音。遇见幽灵时，试试「幽灵 你在守护什么？」"
        "或「对话 幽灵 你好」。当心，交谈不会让幽灵停止攻击！\n"
        "每个角色与每位对话对象的记忆各自独立。用「掌柜 清空记忆」或「幽灵 清空记忆」"
        "清除对应的本地记忆。服务器重启后，所有对话记忆都会清空。\n"
        "开启智能对话后，你的消息、所在地点和双方最近六轮对话会发给潮汐神谕的云端服务，按用量计费。请勿发送隐私信息。"
    ),
    "账号 登录 注册 退出 退出游戏 在线 暂离 返回角色 角色": "输入「在线」查看同行者，「暂离」回到账号，「返回角色」继续游戏。输入「退出游戏」断开连接，之后用「登录 账号 密码」回来。",
    "放弃 离开教学 重新开始 返回大厅": "「放弃」将清理本次教学的武器和临时进度。离场后可选「重新开始」或「返回大厅」。只想休息时请用「退出游戏」。",
}
HELP = {word: text for words, text in TOPICS.items() for word in words.split()}


class CmdGuide(Command):
    key = "help"
    aliases = ["h", "?", "帮助"]
    arg_regex = r"\s|$"

    def func(self):
        topic = self.args.strip().lower()
        if not topic:
            self.msg(GUIDE)
        elif topic in HELP:
            self.msg(HELP[topic])
        elif self.caller.check_permstring("Builder") and topic.isascii():
            # Preserve the native builder reference for explicit technical queries.
            self.caller.execute_cmd(f"原版帮助 {topic}")
        else:
            self.msg("没找到这个主题。输入「帮助」查看分类，或输入「提示」了解当前地点。")


class CmdBuilderDocs(default_cmds.CmdHelp):
    key = "原版帮助"
    aliases = []
    locks = "cmd:perm(Builder)"


class CmdUnknown(Command):
    key = CMD_NOMATCH

    def func(self):
        self.msg("这里没有这条指令。输入 |w帮助|n 查看用法。")


class CmdOutfit(Command):
    """用「衣色 海蓝」选择个人衣色。组队期间优先显示队色。"""

    key = "衣色"
    arg_regex = r"\s|$"

    def func(self):
        color = self.args.strip()
        if color not in COLORS:
            self.msg("输入「衣色 海蓝」更换衣服颜色。可选颜色有" + "、".join(COLORS) + "。")
            return
        self.caller.db.storm_color = color
        team = parties.color(parties.party_id(self.caller))
        self.msg(f"个人衣色已设为{color}。" + (f"目前穿{team}队服，离队后换回个人衣色。" if team else ""))


class CmdStatus(Command):
    key = "状态"
    aliases = ["位置", "生命", "status"]

    def func(self):
        char = self.caller
        place = char.location.get_display_name(char) if char.location else "未知地点"
        hp, limit = char.db.health, char.db.health_max
        health = f"{hp:g}／{limit:g}" if hp is not None and limit else "尚未进入冒险"
        stance = "格挡中" if char.db.combat_parry_mode else "正常"
        area = lines.place(char.location)
        suffix = f"\n{area.label}" if area else ""
        if char.db.storm_identity:
            suffix += f"\n身份　{char.db.storm_identity}"
        if team := parties.color(parties.party_id(char)):
            suffix += f"\n队色　{team}"
        elif char.db.storm_color:
            suffix += f"\n衣色　{char.db.storm_color}"
        if char.db.storm_avatar:
            suffix += f"\n形象　{char.get_display_desc(char)}"
        self.msg(f"|c{char.get_display_name(char)}|n　{place}\n生命　{health}　　姿态　{stance}{suffix}")


class CmdInventory(default_cmds.CmdInventory):
    def func(self):
        items = self.caller.contents
        lines = [f"|c{obj.get_display_name(self.caller)}|n　{obj.db.desc or ''}" for obj in items]
        text = "|w随身物品|n\n" + "\n".join(lines) if items else "你的背包空空如也。"
        self.msg(text=(text, {"type": "inventory"}))


class CmdPose(default_cmds.CmdPose):
    def func(self):
        if self.args.strip():
            self.caller.location.msg_contents(
                ("{you}{action}", {"type": "pose"}), from_obj=self.caller,
                mapping={"action": self.args.strip()},
            )
        else:
            self.msg("你想做什么动作？比如「动作 挥了挥手」。")


class CmdPickUp(default_cmds.CmdGet):
    def func(self):
        caller = self.caller
        if not self.args:
            self.msg("你想拿什么？")
            return
        items = make_iter(caller.search(self.args, location=caller.location, stacked=self.number) or [])
        for item in items:
            if item == caller:
                self.msg("你不能把自己装进背包。")
                return
            if not item.access(caller, "get"):
                line = item.db.get_err_msg or "这件东西拿不走。"
                self.msg(line, coast_story=item_refusal(item, line, "pickup"))
                return
            if not item.at_pre_get(caller):
                return
        for item in items:
            if item.move_to(caller, quiet=True, move_type="get"):
                lines.clear_drop(item)
                item.at_get(caller)
                _notify(caller, item, "捡起", "pickup")
            else:
                self.msg("没能拿起这件东西。", coast_story=dict(kind="result", event="pickup", outcome="failure"))


def _notify(caller, item, action, event):
    caller.msg(f"你{action}了{item.get_display_name(caller)}。",
               coast_story=dict(kind="result", event=event, outcome="success"))
    caller.location.msg_contents(
        "{you}" + action + "了{item}。", mapping={"item": item}, from_obj=caller, exclude=caller,
        coast_story=dict(kind="action", event=event, audience="room"),
    )


class CmdDrop(default_cmds.CmdDrop):
    def func(self):
        caller = self.caller
        if not self.args:
            self.msg("你想放下什么？")
            return
        items = make_iter(caller.search(
            self.args, location=caller, stacked=self.number, nofound_string="你没有这件物品。"
        ) or [])
        if any(not item.at_pre_drop(caller) for item in items):
            return
        for item in items:
            if item.move_to(caller.location, quiet=True, move_type="drop"):
                where = lines.place(caller.location)
                if where and where.region == "party":
                    item.db.storm_dropped_by = caller
                    item.tags.add(where.key, category="storm_drop")
                item.at_drop(caller)
                _notify(caller, item, "放下", "drop")
            else:
                self.msg("这件东西放不下。", coast_story=dict(kind="result", event="drop", outcome="failure"))


class CmdWho(Command):
    key = "who"
    aliases = ["doing", "在线"]

    def func(self):
        from evennia import SESSION_HANDLER

        names = sorted({
            puppet.get_display_name(self.caller)
            for session in SESSION_HANDLER.get_sessions()
            if (puppet := session.get_puppet()) and puppet.access(self.caller, "view")
        })
        self.msg("在线旅人　" + ("、".join(names) if names else "暂无"))


class CmdTime(Command):
    key = "time"
    aliases = ["时间"]

    def func(self):
        self.msg(timezone.now().astimezone(ZoneInfo("Asia/Shanghai")).strftime("北京时间　%Y年%m月%d日 %H时%M分"))


class CmdAbout(Command):
    key = "about"
    aliases = ["关于"]

    def func(self):
        self.msg("风暴海崖 · 古堡之谜\n这是一段中文文字冒险。输入「帮助」查看指令，输入「提示」了解所在的场景。")


class CmdNick(default_cmds.CmdNick):
    """使用原有的个人别名记录，保留匹配方式和通配符。"""
    labels = {"inputline": "指令", "object": "物件", "account": "账号"}
    options = {"列表": "list", "删除": "delete", "清空": "clearall",
               "指令": "inputline", "物件": "object", "账号": "account"}

    def parse(self):
        if self.args.startswith("/"):
            switches, _, rest = self.args.partition(" ")
            self.args = "/".join(self.options.get(s, s) for s in switches.split("/")) + " " + rest
        super().parse()

    def func(self):
        from evennia.typeclasses.attributes import NickTemplateInvalid

        handler = self.caller.nicks
        kinds = [kind for kind in self.labels if kind in self.switches]
        rows = [
            entry for kind in self.labels
            for entry in make_iter(handler.get(category=kind, return_obj=True) or [])
        ]
        if "clearall" in self.switches:
            for entry in rows:
                handler.remove(entry.value[2], category=entry.category)
            self.msg("已清空个人别名。")
        elif "delete" in self.switches:
            arg = self.lhs.lstrip("#")
            targets = [entry for i, entry in enumerate(rows, 1)
                       if entry.category in (kinds or self.labels)
                       and (str(i) == arg if arg.isdigit() else entry.value[2] == arg)]
            for entry in targets:
                handler.remove(entry.value[2], category=entry.category)
            self.msg("已移除别名。" if targets else "没有这个别名。输入「别名」查看列表。")
        elif "list" in self.switches or self.cmdstring == "nicks" or not self.rhs:
            lines = [
                f"{i}　{self.labels[e.category]}　{e.value[2]} → {e.value[3]}"
                for i, e in enumerate(rows, 1)
                if e.category in (kinds or self.labels) and e.value[2].startswith(self.lhs or "")
            ]
            self.msg("\n".join(lines or ["没有匹配的别名。"]) + "\n输入「别名 简称 = 完整指令」设置别名。")
        elif not self.lhs or self.lhs == self.rhs:
            self.msg("请为指令取一个不同的简称。")
        else:
            try:
                for kind in kinds or ["inputline"]:
                    handler.add(self.lhs, self.rhs, category=kind)
            except NickTemplateInvalid:
                self.msg("等号两边要使用相同的参数标记。")
                return
            self.msg(f"已设置别名　{self.lhs} → {self.rhs}")
