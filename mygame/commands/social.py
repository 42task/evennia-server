"""中文玩家通信。沿用 Evennia 的账号命令、权限、频道和私信记录。
Based on Evennia's default comms commands, see world/tutorial/LICENSE.txt.
"""

from django.db.models import Q
from django.utils import timezone
from evennia.commands.default import comms
from evennia.comms.models import Msg
from evennia.utils import create

_CHANNEL_NAMES = {"Public": "公共", "MudInfo": "系统"}
_CHANNEL_KEYS = {value: key for key, value in _CHANNEL_NAMES.items()}
_CHANNEL_DESCS = {"Public discussion": "所有玩家都能参与的讨论", "Connection log": "玩家连接记录"}


def _name(channel):
    return _CHANNEL_NAMES.get(channel.key, channel.key)


class _ChineseSwitches:
    """Normalize switches before the usual account and argument handling."""

    help_category = "交流"
    rhs_split = ("=", "＝")

    def parse(self):
        self.invalid_switch = None
        if self.args.lstrip().startswith("/"):
            switches, *rest = self.args.split(maxsplit=1)
            options = []
            for switch in switches[1:].split("/"):
                option = self.translations.get(switch, switch.lower())
                matches = [key for key in self.switch_options if key.startswith(option)]
                if option not in self.switch_options and len(matches) != 1:
                    # Never turn a misspelled switch into a chat message.
                    self.invalid_switch = switch
                    self.args = ""
                    break
                options.append(option)
            else:
                self.args = "/" + "/".join(options) + (" " + rest[0] if rest else "")
        super().parse()


class CmdChannel(_ChineseSwitches, comms.CmdChannel):
    """
    查看频道并与其他玩家交谈。

      频道                      查看已加入的频道
      频道/全部                 查看所有可用频道
      频道 公共 = 大家好        向公共频道发言
      频道/成员 公共            查看成员
      频道/记录 公共            查看最近二十行，可加「= 行数」向前翻
      频道/加入 公共            加入频道
      频道/退出 公共            退出频道并清除个人别名
      频道/静音 公共            暂停接收消息
      频道/恢复 公共            恢复接收消息
      频道/别名 公共 = 闲聊     设置快捷说法，之后可用「闲聊 你好」
      频道/删除别名 闲聊        删除个人别名
    """

    aliases = [*comms.CmdChannel.aliases, "频道"]
    translations = {
        "全部": "all",
        "列表": "list",
        "成员": "who",
        "记录": "history",
        "历史": "history",
        "加入": "sub",
        "退出": "unsub",
        "静音": "mute",
        "恢复": "unmute",
        "取消静音": "unmute",
        "别名": "alias",
        "删除别名": "unalias",
    }

    def _display(self, subscribed, available=()):
        lines = []
        for channel in [*subscribed, *available]:
            if channel not in subscribed:
                state = "未加入"
            elif self.caller in channel.mutelist:
                state = "已静音"
            else:
                state = "已加入"
            desc = channel.db.desc or ""
            desc = _CHANNEL_DESCS.get(desc, desc)
            aliases = dict.fromkeys([*channel.aliases.all(), *self.get_channel_aliases(channel)])
            aliases = [a for a in aliases if a.lower() not in ("pub", channel.key.lower())]
            extra = "（别名为" + "、".join(aliases) + "）" if aliases else ""
            lines.append(f"|c{_name(channel)}|n　{state}　{desc}{extra}")
        return "\n".join(lines) or "暂无频道。"

    def search_channel(self, channelname, exact=False, handle_errors=True):
        matches = super().search_channel(_CHANNEL_KEYS.get(channelname, channelname), exact, False)
        if not handle_errors:
            return matches
        if len(matches) == 1:
            return matches[0]
        if matches:
            self.msg("找到了多个频道，请输入全名。\n" + "、".join(map(_name, matches)))
        else:
            self.msg(f"找不到「{channelname}」频道，或你没有查看权限。")
        return None

    def func(self):
        if self.invalid_switch is not None:
            self.msg("无法识别这个选项。输入「帮助 频道」查看用法。")
            return
        if any(opt not in self.translations.values() for opt in self.switches):
            # Leave all management operations, including access checks, to Evennia.
            return super().func()
        action = self.switches[0] if self.switches else None
        if action in ("all", "list") or not self.args:
            subscribed, available = self.list_channels()
            if action == "all":
                self.msg("|w可用频道|n\n" + self._display(subscribed, available))
            else:
                self.msg(
                    "|w我的频道|n\n"
                    + self._display(subscribed)
                    + "\n输入「频道/全部」查看可用频道。"
                )
            return
        if action == "unalias":
            success, _ = self.remove_alias(self.args)
            self.msg(f"已删除别名「{self.args}」。" if success else "你没有设置这个别名。")
            return

        target, message = self.lhs, self.rhs
        if not target:
            self.msg("请指定频道。输入「频道 公共 = 消息」向公共频道发言。")
            return
        if not action and message is None and " " in target:
            if not self.search_channel(target, exact=True, handle_errors=False):
                target, message = target.split(" ", 1)
        channel = self.search_channel(target)
        if not channel:
            return
        name = _name(channel)
        if not action and message:
            if not channel.access(self.caller, "send"):
                self.msg(f"你不能在「{name}」频道发言。")
                return
            # The native method strips unsafe markup and delivers the message once.
            self.msg_channel(channel, message.strip())
        elif not action:
            if channel.has_connection(self.caller):
                self.msg(self._display([channel]) + f"\n输入「频道 {name} = 内容」发言。")
            else:
                self.msg(self._display([], [channel]) + f"\n输入「频道/加入 {name}」加入频道。")
        elif action == "who":
            members = [
                item.replace("(muting, offline)", "（静音、离线）")
                .replace("(muting)", "（静音）")
                .replace("(offline)", "（离线）")
                for item in self.channel_list_who(channel)
            ]
            self.msg(f"「{name}」频道成员\n" + ("、".join(members) or "目前无人在线。"))
        elif action == "history":
            try:
                index = int(self.rhs or 0)
                if index < 0:
                    raise ValueError
            except ValueError:
                self.msg("向前翻看的行数须为零或正整数。")
                return
            self.get_channel_history(channel, start_index=index)
        elif action == "sub":
            if channel.has_connection(self.caller):
                self.msg(f"你已经加入「{name}」频道了。")
                return
            success, _ = self.sub_to_channel(channel)
            if success:
                for alias in (self.rhs or "").replace("；", ";").split(";"):
                    if alias.strip():
                        self.add_alias(channel, alias.strip().lower())
            self.msg(f"已加入「{name}」频道。" if success else f"无法加入「{name}」频道。")
        elif action == "unsub":
            success, _ = self.unsub_from_channel(channel)
            self.msg(
                f"已退出「{name}」频道并清除相关别名。" if success else f"无法退出「{name}」频道。"
            )
        elif action == "alias":
            if self.rhs:
                self.add_alias(channel, self.rhs)
                self.msg(f"已将「{name}」频道的个人别名设为「{self.rhs}」。")
            else:
                self.msg("用法为「频道/别名 频道名 = 别名」。")
        elif action == "mute":
            success, _ = self.mute_channel(channel)
            self.msg(f"已将「{name}」频道静音。" if success else f"「{name}」频道已经静音了。")
        elif action == "unmute":
            success, _ = self.unmute_channel(channel)
            self.msg(f"已恢复接收「{name}」频道消息。" if success else f"「{name}」频道未静音。")


class CmdPage(_ChineseSwitches, comms.CmdPage):
    """
    给其他账号发送私信。离线玩家上线后可以查看记录。

      私信 账号名 = 消息
      私信 账号名,另一个账号名 = 消息
      私信/上次                 查看最近发给了谁
      私信                      查看往来私信
      私信 5                    查看最近五条

    不写等号时，可用「私信 账号名 消息」。只写消息将发给上次的收件人。
    """

    aliases = [*comms.CmdPage.aliases, "私信"]
    translations = {"上次": "last", "记录": "list", "列表": "list"}

    def _pages(self, query):
        # Keep Evennia's visibility rules, including untagged legacy pages.
        pages = query.filter(
            Q(db_tags__db_key__iexact="page", db_tags__db_category__iexact="comms")
            | Q(db_tags__isnull=True)
        ).order_by("-db_date_created")
        return (page for page in pages if page.access(self.caller, "read", default=True))

    def _sent(self):
        return self._pages(Msg.objects.get_messages_by_sender(self.caller))

    def _history(self, number):
        incoming = self._pages(Msg.objects.get_messages_by_receiver(self.caller))
        by_id = {page.pk: page for page in self._sent()}
        by_id.update((page.pk, page) for page in incoming)
        pages = sorted(by_id.values(), key=lambda page: page.date_created)
        lines = []
        for page in pages[-number:]:
            if self.caller in page.senders:
                direction = "发给 |c" + "、".join(obj.key for obj in page.receivers)
            else:
                direction = "来自 |g" + "、".join(obj.key for obj in page.senders)
            when = page.date_created
            if timezone.is_aware(when):
                when = timezone.localtime(when)
            lines.append(f"{when:%Y-%m-%d %H:%M}　{direction}|n　{page.message}")
        self.msg("|w私信记录|n\n" + "\n".join(lines) if lines else "你还没有收发过私信。")

    def func(self):
        if self.invalid_switch is not None:
            self.msg("无法识别这个选项。输入「帮助 私信」查看用法。")
            return
        if "last" in self.switches:
            last = next(self._sent(), None)
            if last:
                names = "、".join(obj.key for obj in last.receivers)
                self.msg(f"上次发给 |c{names}|n 的私信\n{last.message}")
            else:
                self.msg("你还没有发过私信。")
            return
        if not self.args or self.args.isdecimal():
            self._history(int(self.args or 0))
            return
        if "list" in self.switches:
            self.msg("输入「私信/记录 5」可查看最近五条私信。")
            return
        targets = []
        if self.rhs is not None:
            message = self.rhs
            if not message or not self.lhs:
                self.msg("请输入「私信 账号名 = 消息」。")
                return
            for name in self.lhs.replace("，", ",").split(","):
                matches = self.caller.search(name.strip(), quiet=True) if name.strip() else []
                if len(matches) != 1:
                    self.msg(f"无法确定收件人「{name.strip()}」，请核对账号全名。")
                    return
                targets.append(matches[0])
        else:
            message = self.args
            name, _, rest = self.args.partition(" ")
            if rest:
                matches = self.caller.search(name, quiet=True)
                if len(matches) == 1:
                    targets, message = matches, rest.strip()
            if not targets:
                last = next(self._sent(), None)
                if last:
                    targets = last.receivers
        if not targets:
            self.msg("请指定收件人。输入「私信 账号名 = 消息」。")
            return
        self._deliver(targets, message)

    def _deliver(self, targets, message):
        caller = self.caller
        allowed = []
        for target in dict.fromkeys(targets):
            if target.access(caller, "msg"):
                allowed.append(target)
            else:
                self.msg(f"你不能向「{target.key}」发送私信。")
        if not allowed:
            return
        if message.startswith(":"):
            message = f"{caller.key} {message.strip(':').strip()}"
        readers = " or ".join(f"id({obj.id})" for obj in [*allowed, caller])
        create.create_message(
            caller,
            message,
            receivers=allowed,
            locks=(
                f"read:{readers} or perm(Admin);"
                f"delete:id({caller.id}) or perm(Admin);"
                f"edit:id({caller.id}) or perm(Admin)"
            ),
            tags=[("page", "comms")],
        )
        names = []
        story = dict(kind="chat", role="player", speaker=caller.key, name=caller.key, delivery="page")
        for target in allowed:
            if target != caller:
                target.msg(f"|g【私信】|n|c{caller.key}|n　{message}", coast_story=story)
            offline = hasattr(target, "sessions") and not target.sessions.count()
            names.append(target.key + ("（离线，上线后可查看）" if offline else ""))
        self.msg(f"已发给 |c{'、'.join(names)}|n　{message}", coast_story=story)
