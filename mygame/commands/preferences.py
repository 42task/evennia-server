"""中文界面偏好，沿用 Evennia 6.1 的选项校验、会话标志、色表和权限。"""

import codecs

from django.conf import settings
from evennia.commands.default import account, general

_ROLES = {
    "guest": "访客",
    "player": "玩家",
    "helper": "助手",
    "builder": "建造者",
    "admin": "管理员",
    "developer": "开发者",
}
_STYLES = {
    "border_color": "边框颜色",
    "column_names_color": "表头颜色",
    "timezone": "时区",
    **{
        f"{key}_{item}": title + label
        for key, title in (("header", "标题"), ("separator", "分隔线"), ("footer", "页脚"))
        for item, label in (
            ("star_color", "星号颜色"),
            ("text_color", "文字颜色"),
            ("fill", "填充"),
        )
    },
}
_COLORS = {
    "n": "默认",
    "r": "红色",
    "g": "绿色",
    "y": "黄色",
    "b": "蓝色",
    "m": "紫色",
    "c": "青色",
    "w": "白色",
    "x": "深灰色",
    "X": "黑色",
    "W": "浅灰色",
    **{key: "暗" + name + "色" for key, name in zip("RGYBMC", "红绿黄蓝紫青")},
}
_ZONES = {
    "UTC": "协调世界时",
    "Asia/Shanghai": "北京时间",
    "Asia/Hong_Kong": "香港时间",
    "Asia/Taipei": "台北时间",
    "Asia/Tokyo": "东京时间",
}
_FLAGS = {
    "ANSI": "基础颜色",
    "CLIENTNAME": "客户端名称",
    "ENCODING": "编码",
    "MCCP": "数据压缩",
    "NOGOAHEAD": "禁用继续信号",
    "NOPROMPTGOAHEAD": "禁用提示符继续信号",
    "MXP": "扩展标记",
    "NOCOLOR": "禁用颜色",
    "NOPKEEPALIVE": "空操作保活",
    "OOB": "带外消息",
    "RAW": "原始文本",
    "SCREENHEIGHT": "高度",
    "SCREENWIDTH": "宽度",
    "AUTORESIZE": "自动调整尺寸",
    "SCREENREADER": "读屏",
    "TERM": "终端",
    "UTF-8": "支持通用字符编码",
    "XTERM256": "256色",
    "INPUTDEBUG": "输入调试",
    "FORCEDENDLINE": "强制换行",
    "LOCALECHO": "本地回显",
    "TRUECOLOR": "真彩色",
    "ISTYPING": "正在输入提示",
}


def _key(labels, value):
    return next((key for key, label in labels.items() if value == label), value)


class CmdAccess(general.CmdAccess):
    """查看权限等级以及当前角色和账号所属的权限组。"""

    aliases = [*general.CmdAccess.aliases, "权限"]

    def func(self):
        def names(roles, separator="、"):
            return separator.join(_ROLES.get(role.lower(), role) for role in roles) or "无"

        caller = self.caller
        owner = caller.account
        admin = owner and owner.is_superuser
        lines = [
            "|w权限等级（由低到高）|n",
            names(settings.PERMISSION_HIERARCHY, " → "),
            "|w角色权限|n　" + ("超级用户" if admin else names(caller.permissions.all())),
        ]
        if owner:
            lines.append(
                "|w账号权限|n　" + ("超级用户" if admin else names(owner.permissions.all()))
            )
        self.msg("\n".join(lines))


class _Preference:
    help_category = "显示设置"
    rhs_split = ("=", "＝")

    def parse(self):
        # Translate only the switch, never a user-supplied value.
        if self.args.lstrip().startswith("/"):
            option, *rest = self.args.split(maxsplit=1)
            option = {"保存": "save", "重置": "clear", "清除": "clear"}.get(option[1:], option[1:])
            if not option or not any(s.startswith(option) for s in self.switch_options):
                self.msg("没有这个选项。单独输入命令可查看用法。")
                self.args = ""
            else:
                self.args = "/" + option + (" " + rest[0] if rest else "")
        super().parse()


class CmdStyle(_Preference, account.CmdStyle):
    """用「样式 边框颜色 = 青色」调整显示，用「样式/重置 边框颜色」恢复默认。"""

    aliases = ["样式"]

    def _value(self, option):
        value = str(option.value)
        if option.key.endswith("_color"):
            return f"|{value}{_COLORS.get(value, value)}|n"
        return _ZONES.get(value, value) if option.key == "timezone" else value

    def list_styles(self):
        lines = ["|w显示样式|n"]
        for option in self.account.options.all(return_objs=True):
            lines.append(f"{_STYLES.get(option.key, option.key)}　{self._value(option)}")
        self.msg("\n".join(lines) + "\n" + self.__doc__.strip())

    def set(self):
        options = self.account.options
        key = _key(_STYLES, self.lhs)
        value = self.rhs
        if "clear" in self.switches and key in options.options_dict:
            value = options.options_dict[key][2]
        elif not value:
            self.msg(self.__doc__.strip())
            return
        elif key == "timezone":
            value = _key(_ZONES, "北京时间" if value in ("北京", "上海", "中国") else value)
        elif key.endswith("_color"):
            value = _key(_COLORS, value + "色" if value in "红绿黄蓝紫青白黑" else value)
        try:
            option = options.set(key, value)
        except ValueError:
            self.msg("未能应用样式。请核对选项名称和取值，输入「样式」查看列表。")
            return
        self.msg(f"已将{_STYLES.get(option.key, option.key)}设为{self._value(option)}。")


def _display(value):
    if isinstance(value, bool):
        return "开" if value else "关"
    if isinstance(value, dict):
        return "、".join(str(size) for size in value.values()) or "自动"
    if str(value).startswith("Evennia Webclient"):
        return "网页客户端"
    return str(value) if value is not None else "未设置"


class CmdOption(_Preference, account.CmdOption):
    """输入「设置 读屏 = 开」更改选项。「设置/保存」保存当前设置，「设置/清除」清除已保存的设置。"""

    aliases = [*account.CmdOption.aliases, "设置"]

    def _convert(self, key, value):
        if key in ("TERM", "CLIENTNAME"):
            return value
        if key == "ENCODING":
            codecs.lookup(value)
            return value
        if key in ("SCREENHEIGHT", "SCREENWIDTH"):
            size = int(value)
            if size <= 0 or size > 10000:
                raise ValueError
            return {0: size}
        if value.lower() in ("开", "开启", "是", "启用", "true", "on", "yes", "1"):
            return True
        if value.lower() in ("关", "关闭", "否", "禁用", "false", "off", "no", "0"):
            return False
        raise ValueError

    def func(self):
        if not self.session:
            return
        flags = self.session.protocol_flags
        attrs = self.caller.attributes
        saved = dict(attrs.get("_saved_protocol_flags", default={}))
        save, clear = "save" in self.switches, "clear" in self.switches
        if not self.args:
            if save or clear:
                saved = dict(flags) if save else {}
                attrs.add("_saved_protocol_flags", saved)
                self.msg("已保存当前设置。" if save else "已清除之前保存的设置。")
            lines = ["|w客户端设置|n"]
            for key, label in _FLAGS.items():
                if key in flags:
                    state = ""
                    if key in saved:
                        state = "（已保存）" if flags[key] == saved[key] else "（已修改）"
                    lines.append(f"{label}　{_display(flags[key])}{state}")
            self.msg("\n".join(lines) + "\n" + self.__doc__.strip())
            return
        key = _key(_FLAGS, self.lhs.upper())
        if key not in _FLAGS:
            self.msg("未找到这项设置。输入「设置」查看当前选项。")
            return
        label = _FLAGS[key]
        if self.rhs:
            try:
                value = self._convert(key, self.rhs)
            except (LookupError, ValueError):
                if key == "ENCODING":
                    self.msg("无法识别这种编码。可以试试「设置 编码 = utf-8」。")
                elif key in ("SCREENHEIGHT", "SCREENWIDTH"):
                    self.msg(f"请将{label}设为 1 到 10000 之间的整数。")
                else:
                    self.msg(f"请将「{label}」设为「开」或「关」。")
                return
            if key in ("SCREENHEIGHT", "SCREENWIDTH"):
                self.session.update_flags(**{key: value, "AUTORESIZE": False})
            else:
                self.session.update_flags(**{key: value})
        if save and key in flags:
            saved[key] = flags[key]
        elif clear:
            saved.pop(key, None)
        if save or clear:
            attrs.add("_saved_protocol_flags", saved)
        status = "，已保存" if save and key in saved else "，已清除保存值" if clear else ""
        self.msg(f"{label}　{_display(flags.get(key))}{status}。")


class CmdColor(account.CmdColorTest):
    """输入「颜色 基础」「颜色 256」或「颜色 真彩」查看当前客户端的颜色效果。"""

    aliases = ["颜色"]
    help_category = "显示设置"

    def func(self):
        palette = self.args.lower().removesuffix("色")
        self.args = {"基础": "ansi", "16": "ansi", "256": "xterm256", "真彩": "truecolor"}.get(
            palette, palette
        )
        if not self.args.startswith(("a", "x", "t")):
            super().msg(self.__doc__.strip())
            return
        super().func()

    def msg(self, text=None, *args, **kwargs):
        # Reuse the native tables and color codes, replacing only their explanations.
        if not isinstance(text, str):
            return super().msg(text, *args, **kwargs)
        if text.startswith("ANSI colors"):
            text = "|w基础色　亮字　暗字　亮底　暗底|n\n" + text.partition("\n")[2]
        elif text.startswith("||X"):
            text = (
                "||X 黑色　||/ 换行　||- 制表　||_ 空格　||* 反色　||u 下划线　||n 恢复\n"
                "先写文字颜色，再写底色，例如 ||r||[B 表示蓝底红字。亮底色需要支持 256 色。"
            )
        elif text.startswith("Xterm256 colors"):
            text = "|w256 色表|n　左边是文字颜色，右边是底色。\n" + text.partition("\n")[2]
        elif text.lstrip().startswith("True Colors"):
            text = (
                "|w真彩色|n　如果下方色带过渡平滑，说明客户端支持真彩色。\n"
                + text.lstrip().partition("\n")[2]
            )
            text = text.replace("fg:", "文字").replace("bg:", "底色").replace(" to ", " 至 ")
        super().msg(text, *args, **kwargs)
