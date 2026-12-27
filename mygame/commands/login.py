"""Chinese login prompts. Reuse the account's authentication and password validators."""

import re
from django.conf import settings
from evennia.commands.default import unloggedin
from evennia.commands.default import account as account_commands
from evennia.utils import logger
from evennia.utils.utils import class_from_module
from server.conf.connection_screens import connection_screen


class CmdConnect(unloggedin.CmdUnconnectedConnect):
    aliases = [*unloggedin.CmdUnconnectedConnect.aliases, "登录", "登陆"]


class CmdLoginHelp(unloggedin.CmdUnconnectedHelp):
    def func(self):
        self.msg(connection_screen() + "\n输入「读屏」可切换读屏模式。")


class CmdDisconnect(unloggedin.CmdUnconnectedQuit):
    def func(self):
        self.caller.sessionhandler.disconnect(self.caller, "已断开连接，期待你再来。")


class CmdRegister(unloggedin.CmdUnconnectedCreate):
    aliases = [*unloggedin.CmdUnconnectedCreate.aliases, "注册", "创建账号"]

    def at_pre_cmd(self):
        if not settings.NEW_ACCOUNT_REGISTRATION_ENABLED:
            self.msg("暂时不开放注册。")
            return True
        return super().at_pre_cmd()

    def func(self):
        session = self.caller
        parts = [part.strip() for part in re.split('"', self.args) if part.strip()]
        if len(parts) == 1:
            parts = parts[0].split(None, 1)
        if len(parts) != 2:
            self.msg("请输入「注册 账号 密码」，含空格的部分请用英文双引号括起来。")
            return
        Account = class_from_module(settings.BASE_ACCOUNT_TYPECLASS)
        name, password = parts
        name = Account.normalize_username(name)
        answer = yield f"确认创建账号「{name}」吗？输入「是」确认，输入「否」取消。"
        if answer.strip().lower() not in ("是", "确认", "确定", "y", "yes"):
            self.msg("已取消注册。")
            return
        account, errors = Account.create(
            username=name, password=password, ip=session.address, session=session
        )
        if account:
            user = f'"{name}"' if " " in name else name
            self.msg(f"账号创建成功。输入「登录 {user} 你的密码」进入游戏。")
        else:
            self.msg("|r" + "\n".join(errors) + "|n")


# Preserve Evennia's character limits, access checks, and account ownership checks.


class CmdCharCreate(account_commands.CmdCharCreate):
    def func(self):
        if self.lhs and not self.rhs:
            self.rhs = "一位初来乍到的旅人。"
        super().func()


class CmdCharDelete(account_commands.CmdCharDelete):
    def func(self):
        if not self.args:
            self.msg("请输入「删除角色 角色名」。")
            return
        account = self.account
        matches = [obj for obj in account.characters if obj.key.casefold() == self.args.casefold()]
        if len(matches) != 1:
            self.msg("找不到这个角色。" if not matches else "有多个同名角色，请联系管理员。")
            return
        obj = matches[0]
        if not obj.access(account, "delete"):
            self.msg("你无权删除该角色。")
            return
        key = obj.key
        answer = yield f"|r将永久删除「{key}」，无法撤销。|n输入「是」确认删除，输入其他内容取消。"
        if answer.strip().lower() not in ("是", "yes"):
            self.msg("已取消删除。")
            return
        if obj not in account.characters or not obj.access(account, "delete"):
            self.msg("角色信息有变，已取消删除。")
            return
        account.characters.remove(obj)
        obj.delete()
        self.msg(f"角色「{key}」已删除。")
        logger.log_sec(f"Character Deleted: {key} (Caller: {account}, IP: {self.session.address}).")
