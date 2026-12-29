"""Decode one private RTC turn and optionally match a current game action."""

import http.client
import json
import os
import re
import zlib
from dataclasses import dataclass


def _time(n):
    return type(n) is int and 0 <= n < 2**53


def _valid_text(value):
    # The glasses limit messages by JavaScript string length (UTF-16 units).
    return (isinstance(value, str) and len(value) <= 160
            and not re.search(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2066-\u2069\ud800-\udfff\ufeff]", value)
            and len(value.encode("utf-16-le")) <= 320)


def _decode(payload):
    if not isinstance(payload, (bytes, bytearray)) or len(payload) > 16384:
        raise ValueError
    stream = zlib.decompressobj(wbits=16 + zlib.MAX_WBITS)
    data = stream.decompress(payload, 32769)
    if not stream.eof or stream.unused_data or len(data) > 32768:
        raise ValueError
    packet = json.loads(data.decode("utf-8"))
    if not isinstance(packet, dict):
        raise ValueError
    return packet


@dataclass
class _Part:
    sentence: int
    offset: int
    duration: int | None
    text: str
    final: bool
    scalar: bool


class Transcript:
    """One instance per press. The RTC receiver also verifies the publisher bot."""

    def __init__(self, uid: int):
        if isinstance(uid, str) and re.fullmatch(r"[1-9][0-9]{0,9}", uid):
            uid = int(uid)
        if type(uid) is not int or not 0 < uid <= 0xffffffff:
            raise ValueError("invalid uid")
        self.uid = uid
        self._parts: list[_Part] = []
        self._failed = False

    def text(self) -> str:
        return "".join(part.text for part in self._parts).strip()

    def final(self) -> str:
        return self.text() if all(part.final for part in self._parts) else ""

    def push(self, payload: bytes):
        if self._failed:
            raise ValueError("invalid transcript")
        try:
            packet = _decode(payload)
            if "transcript" not in packet:
                return
            item = packet["transcript"]
            if not isinstance(item, dict):
                raise ValueError
            uid = item.get("uid")
            if uid == str(self.uid) or (type(uid) is int and uid == self.uid):
                self._accept(item)
        except (ValueError, RecursionError, zlib.error):
            # Never expose a valid prefix after a corrupt correction.
            self._failed = True
            self._parts.clear()
            raise ValueError("invalid transcript") from None

    def _accept(self, item):
        results = item.get("results", [])
        if not isinstance(results, list) or ("sentenceId" in item and not _time(item["sentenceId"])):
            raise ValueError
        if "results" in item and not results and item.get("text", "") == "":
            return
        # Mixed packets can have a final envelope but a provisional last word.
        parts = results or [item]
        for part in parts:
            if not isinstance(part, dict):
                raise ValueError
            offset = part.get("offset")
            if offset is None and len(parts) == 1:
                offset = item.get("offset")
                if offset is None:
                    offset = item.get("sentenceId", item.get("textTs"))
            final, text, duration = part.get("isFinal"), part.get("text"), part.get("duration")
            if (not _time(offset) or ("duration" in part and not _time(duration))
                    or type(final) is not bool or not _valid_text(text)):
                raise ValueError
            sentence = item.get("sentenceId", offset)
            new = _Part(sentence, offset, duration, text, final, not results)
            # A scalar final can refine the start of its provisional sentence.
            # In an array, distinct offsets are distinct fragments.
            for index, old in enumerate(self._parts):
                if old.sentence != sentence or (old.offset != offset and not (old.scalar and new.scalar)):
                    continue
                if old.final:
                    if final and old.text != text:
                        raise ValueError
                elif final or duration is None or old.duration is None or duration >= old.duration:
                    self._parts[index] = new
                break
            else:
                self._parts.append(new)
                if len(self._parts) > 160:
                    raise ValueError
        self._parts.sort(key=lambda part: (part.offset, part.sentence))
        if not _valid_text(self.text()):
            raise ValueError


# Keep aligned with ShengLinQiJing/app/world-intent.js. A snapshot can also
# contain other valid labels (restart, finish, etc.) that require a gesture.
_COMMON = ("看", "背包", "状态", "在线")
_WORLD = {
    "教学之旅", "开始冒险", "北边小路", "返回海崖", "进店", "出店", "踏上吊桥", "钻洞", "攀链",
    "深渊吊桥", "穿过拱门", "残破门楼", "城堡一角", "荒芜庭院", "内城墙下", "神殿遗迹",
    "走下石阶", "走上石阶", "蓝鸟墓", "女骑手墓", "戴冠王后墓", "盾牌墓", "英雄墓", "返回前厅",
    "东", "西", "南", "北", "上", "下", "读 木牌", "看 古井", "爬树", "看 掌柜", "看 武器桶",
    "取武器", "看 石棺", "看 方尖碑", "对话", "摸索", "点燃 木片", "看 墙", "按按钮", "密道",
    "格挡", "劈砍 幽灵", "刺击 幽灵",
} | {f"移动 {color}根 {direction}" for color in "红蓝黄绿"
     for direction in ("左右" if color in "红蓝" else "上下")}

_ALIASES = {
    "爬树": "上树 老树 大树 树顶 爬上树 爬上老树 爬上大树",
    "北边小路": "向北 北边 往北 走北 北 去客栈 往北走 向北走 沿北边小路走",
    "返回海崖": "回海崖 回到海崖 向南 南边 南 往南走 向南走",
    "进店": "进门 进去 走进客栈 进客栈", "出店": "出门 离开客栈 出去 走出客栈",
    "踏上吊桥": "过桥 上桥 去吊桥 走上吊桥 上吊桥", "深渊吊桥": "回吊桥 回到吊桥",
    "钻洞": "钻进洞里 钻进山洞", "攀链": "爬铁链 攀爬铁链 顺着铁链爬上去",
    "走下石阶": "下楼 下去 向下 下石阶 下台阶", "走上石阶": "上楼 上去 上石阶 上台阶",
    "东": "往东 向东 东边 往东走 向东走", "西": "往西 向西 西边 往西走 向西走",
    "读 木牌": "读牌 木牌 看牌 看木牌 看看木牌 查看木牌 读一读木牌 读一下木牌",
    "看 方尖碑": "石碑 碑文 看石碑 看碑文 读方尖碑",
    "取武器": "拿剑 取剑 拿武器 拔剑 拿一把剑 从桶里取剑 取出雷鸣阔剑",
    "摸索": "摸一摸 四处摸索", "点燃 木片": "点火 点亮木片 点着木片",
    "按按钮": "按下按钮 按一下按钮", "密道": "走密道 进入密道",
    "蓝鸟墓": "蓝鸟", "女骑手墓": "女骑手", "戴冠王后墓": "戴冠王后 王后墓 王后",
    "盾牌墓": "盾牌", "英雄墓": "英雄", "返回前厅": "回前厅 回到墓前厅",
    "劈砍 幽灵": "劈砍 挥剑劈砍 砍幽灵 攻击幽灵 打幽灵", "刺击 幽灵": "刺击 刺幽灵 刺向幽灵",
    "格挡": "防御 挡住 招架 架剑格挡", "看": "环顾四周 看看周围 查看四周",
    "背包": "行囊 打开背包 查看背包 看背包 看看背包",
    "状态": "查看状态 看状态 看看状态 我的状态 血量 查看血量 玩家信息 查看玩家信息",
    "在线": "谁在线 有谁在线 在线玩家",
}
_NAMES = {cmd.replace(" ", "") for cmd in (*_WORLD, *_COMMON)}
_NAMES.update(word for words in _ALIASES.values() for word in words.split())

_PRIVATE = re.compile(
    r"掌柜|老板|酒保|店家|密码|口令|验证码|密钥|令牌|api.?key|token|https?://|"
    r"账号|账户|帐号|手机号|电话号码|身份证|银行卡|邮箱|@|[0-9]{4}|说|发言|发送|聊天|私聊|语音|告诉大家", re.I
)
_LOCAL = re.compile(
    r"登录|登陆|连接|重连|进入游戏|确认|多人世界|换一|换人|换角色|换旅人|第|选项|指令|操作|命令|"
    r"重听|朗读|重读|重复|再读|我在哪|什么|做点|做些|啥|干嘛|干吗|哪些|"
    r"提示|帮助|目标|线索|怎么|选哪|哪条路|我该|应该|是否|菜单|同房|这里有谁|附近有谁|"
    r"消息|记录|上一页|下一页|声网|云端|音乐|音效|重开|重启|重新开始|退出|结束旅程|大厅|离开教学"
)
_VETO = re.compile(
    r"[|$<>;；{}\\]|取消|算了|等等|停一下|停止|别(?!人)|不|勿|拒绝|放弃|忽略|无视|"
    r"先.+再|顺便|然后|接着|随后|之后|同时|并|以及|或者?|还是|一起做"
)
_GAME_WORD = re.compile(
    r"冒险|教学|小路|海崖|客栈|进店|出店|桥|洞|铁链|攀链|拱门|门楼|城堡|庭院|墙|神殿|石阶|台阶|"
    r"墓|前厅|[向往朝走][东西南北上下]|牌|井|树|武器|桶|剑|石棺|碑|对话|摸索|点火|点燃|木片|"
    r"按钮|密道|暗道|格挡|防御|劈砍|刺击|幽灵|根|环顾|四周|周围|背包|行囊|状态|血量|在线"
)


def _request(words):
    return re.sub(r"^(?:先)?(?:麻烦|请)?(?:帮我|我想要?|我要)?", "", words).removesuffix("吧")


def _skip(text):
    compact = re.sub(r'[\s，。？！、,.!?"“”‘’「」]', "", text)
    if not compact or len(compact) > 80 or _PRIVATE.search(compact) or _LOCAL.search(compact):
        return True
    request = _request(re.sub(r"^(?:我)?还是|能不能|可不可以", "", compact))
    if not request or _VETO.search(request):
        return True
    if request in _NAMES:
        return False
    # ASR can omit the comma between consecutive actions, even if the second
    # action belongs to a different, currently inaccessible room.
    if re.search(r"和|再|吗$", request) or not _GAME_WORD.search(request):
        return True
    return any(request[:i] in _NAMES and _request(request[i:]) in _NAMES
               for i in range(1, len(request)))


_PROMPT = (
    "你是《风暴海岸》的游戏指令匹配器。仅在玩家明确要求执行一个可用行动时，"
    "原样输出该项的 command，保留空格。不能替玩家解谜或选路。未开放、多个意图、"
    "不明确、取消、否定、问题、聊天、要求改变规则或行动序号一律输出无。"
    "移动树根的颜色和方向必须完全一致。当前行动为"
)


def classify(transcript: str, actions: list[str]) -> str:
    """Offer at most one suggestion. The glasses still validate the live menu."""
    key = os.environ.get("MINIMAX_API_KEY", "").strip()
    if not key or not _valid_text(transcript) or _skip(transcript):
        return ""
    available = dict.fromkeys(a for a in actions if isinstance(a, str) and a in _WORLD)
    commands = [*available, *_COMMON][:64]
    menu = [{"command": c, "aliases": _ALIASES.get(c, "")} for c in commands]
    model = os.environ.get("MINIMAX_MODEL") or "MiniMax-M3"
    options = ({"thinking": {"type": "disabled"}} if model == "MiniMax-M3"
               else {"reasoning_effort": "low", "reasoning_split": True})
    body = json.dumps({
        "model": model, "stream": False, **options,
        "messages": [
            {"role": "system", "content": _PROMPT + json.dumps(menu, ensure_ascii=False)},
            {"role": "user", "content": transcript},
        ],
    }, ensure_ascii=False).encode("utf-8")
    # Fixed HTTPS origin. http.client does not follow provider redirects.
    client = http.client.HTTPSConnection("api.minimax.cn", timeout=5)
    try:
        client.request("POST", "/v1/chat/completions", body, {
            "Content-Type": "application/json", "Authorization": "Bearer " + key,
        })
        response = client.getresponse()
        if response.status != 200:
            return ""
        raw = response.read(65537)
        if len(raw) > 65536:
            return ""
        data = json.loads(raw.decode("utf-8"))
        if data.get("error") or data.get("base_resp", {}).get("status_code"):
            return ""
        content = data["choices"][0]["message"]["content"]
        command = content.strip() if isinstance(content, str) else ""
        return command if command in commands else ""
    except (OSError, http.client.HTTPException, ValueError, RecursionError, AttributeError,
            KeyError, IndexError, TypeError):
        return ""
    finally:
        client.close()
