"""Chinese commands for forming a party and speaking privately across rooms."""

from evennia import Command
from evennia.utils.ansi import raw

from world import parties


PARTY_HELP = (
    "输入「组队」创建队伍，再用「邀请 角色名」邀请在线旅人。也可以直接邀请。\n"
    f"收到邀请后，在 {parties.INVITE_SECONDS} 秒内输入「接受邀请」或「拒绝邀请」。"
    f"每队最多 {parties.capacity()} 人。\n"
    "输入「队伍」查看成员，用「队聊 内容」与在线队友交谈。队员各自过桥后进入同一座古堡。\n"
    "输入「离队」退出，队长离开后由最早加入的队员接任。只有队长能「解散队伍」。"
)


class CmdFormParty(Command):
    key = "组队"
    aliases = ["邀请"]
    arg_regex = r"\s|$"

    def func(self):
        from world.lines import online

        name = self.args.strip().casefold()
        caller = self.caller
        if not name:
            if self.cmdname == "邀请":
                self.msg("用法　邀请 角色名")
            elif parties.party_id(caller):
                self.msg("你已有队伍，输入「队伍」查看。")
            else:
                parties.create(caller)
            return
        matches = {
            player for player in online()
            if player.access(caller, "view")
            and player.get_display_name(caller).casefold() == name
        }
        if not matches:
            self.msg("未找到这位在线旅人，输入「在线」查看角色名。")
        elif len(matches) != 1:
            self.msg("有多位同名旅人，暂时无法邀请。")
        else:
            parties.invite(caller, matches.pop())


class CmdAnswerParty(Command):
    key = "接受邀请"
    aliases = ["拒绝邀请"]
    arg_regex = r"$"

    def func(self):
        parties.reply(self.caller, accept=self.cmdname == "接受邀请")


class CmdLeaveParty(Command):
    key = "离队"
    aliases = ["解散队伍"]
    arg_regex = r"$"

    def func(self):
        parties.leave(self.caller, disband=self.cmdname == "解散队伍")


class CmdParty(Command):
    key = "队伍"
    aliases = ["队聊"]
    arg_regex = r"\s|$"

    def func(self):
        from world.lines import place

        caller = self.caller
        roster = parties.members(caller)
        speech = self.args.strip()
        if not roster:
            self.msg("你还没有队伍。输入「组队」创建，或「帮助 组队」查看玩法。")
        elif speech:
            for member in roster:
                name = caller.get_display_name(member)
                member.msg(f"【队伍】{name}：{raw(speech)}", from_obj=caller,
                           coast_story=dict(kind="chat", role="player", speaker=name, name=name,
                                            delivery="party", audience="party"))
        elif self.cmdname == "队聊":
            self.msg("用法　队聊 内容")
        else:
            lines = []
            for index, member in enumerate(roster):
                role = "队员" if index else "队长"
                where = "离线"
                if member.has_account and member.location:
                    where = member.location.key
                    if area := place(member.location):
                        where += f"（{area.label}）"
                lines.append(f"{role}　{member.get_display_name(caller)}　{where}")
            lines.append(f"队色　{parties.color(parties.party_id(caller))}")
            lines.append(f"{len(roster)}/{parties.capacity()} 人　输入「队聊 内容」与队友交谈。")
            self.msg("\n".join(lines))


PARTY_COMMANDS = [CmdFormParty, CmdAnswerParty, CmdLeaveParty, CmdParty]
