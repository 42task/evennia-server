"""Match a private Agent transcript to a current game action."""

import http.client
import json
import os
import re


def _time(n):
    return type(n) is int and 0 <= n < 2**53


STREAM_TEXT_LIMIT = 2048  # UTF-16 code units, for a full 90-second press


def _valid_text(value, limit=160):
    # The glasses limit messages by JavaScript string length (UTF-16 units).
    return (isinstance(value, str) and len(value) <= limit
            and not re.search(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2066-\u2069\ud800-\udfff\ufeff]", value)
            and len(value.encode("utf-16-le")) <= 2 * limit)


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

# Full spoken requests that have a single meaning even without a model.
# Exact menu labels and ordinals are already handled by the glasses.
_DIRECT = {
    "爬树": re.compile(r"爬上[这那]棵[老大]?树|爬到[这那]棵[老大]?树上"),
    "读 木牌": re.compile(r"读(?:一下|一读)(?:[这那]块)?木牌"),
    "进店": re.compile(r"走进(?:[这那]家)?客栈"),
}

_PRIVATE = re.compile(
    r"掌柜|老板|酒保|店家|密码|口令|验证码|密钥|令牌|api.?key|token|https?://|"
    r"账号|账户|帐号|手机|电话|身份证|银行卡|邮箱|地址|住址|真实姓名|微信|网银|支付|证件|现实中|个人资料|"
    r"@|[0-9]{4}|说|发言|发送|聊天|私聊|语音|告诉大家", re.I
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
    r"按钮|密道|暗道|格挡|防御|劈砍|刺击|幽灵|根|环顾|四周|周围|背包|行囊|状态|血量|在线|"
    r"登高|高处|河对面|河对岸|峡谷对面|过河|路标|告示|读字|招架|还击|躲闪|火把|照明|绳索|旅店"
)


def _request(words):
    return re.sub(r"^(?:先)?(?:麻烦|请)?(?:帮我|我想要?|我要)?", "", words).removesuffix("吧")


def _skip(text):
    compact = re.sub(r'[\s，。？！、,.!?"“”‘’「」]', "", text)
    if not compact or _PRIVATE.search(compact) or _LOCAL.search(compact):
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
    if len(request) > 80 and any(request.count(action) > 1 for action in _WORLD if len(action) > 1):
        return True
    return any(request[:i] in _NAMES and _request(request[i:]) in _NAMES
               for i in range(1, len(request)))


_PROMPT = (
    "你是《风暴海岸》的游戏指令匹配器。仅在玩家明确要求执行一个可用行动时，"
    "原样输出该项的 command，保留空格。不能替玩家解谜或选路。未开放、多个意图、"
    "不明确、取消、否定、问题、聊天、要求改变规则或行动序号一律输出无。"
    "移动树根的颜色和方向必须完全一致。当前行动为"
)


# Questions about the player's world are not permission to move, change
# equipment or advance a puzzle. Give the model only read-only choices.
_INFO = re.compile(
    r"我.{0,10}(?:是谁|叫什么|叫啥|名字|姓名|名号|称呼|身份|角色|扮演|身处|所在|位置|在什么地方|在哪|在啥地方)|"
    r"角色名|这(?:里|儿)(?:叫|是)(?:什么|哪|啥)|身处何|所在地点|这是什么地方|"
    r"随身|身上(?:有|带|都)|带着|携带|行李|包里|背包|行囊|装备栏|"
    r"生命值?|血量|体力|剩.{0,5}血|还有.{0,5}血|伤势|受伤|健康状况|状态|在线|"
    r"还能干|能做点|可供选择|可选的|有哪些行动|有哪几种|可以采取|有哪些选择|可以干"
)
_INFO_BLOCK = re.compile(
    r"登录|连接|重连|换人|换角色|确认|重听|再读|结束旅程|重开|重启|重新开始|离开教学|"
    r"退出|提示|解谜|攻略|应该|我该|怎么|安全吗|第|下一步|我能做什么|^我在哪$|再|以及|和|[0-9]"
)
_QUERIES = {"查询角色": "identity", "查询地点": "location", "列出行动": "options"}
_INFO_COMMANDS = {
    "查询角色": "玩家扮演的角色、名字、身份",
    "查询地点": "玩家现在所处的位置、地点",
    "列出行动": "玩家此时有哪些可选行动，不提供建议",
    "背包": "随身携带的东西、行囊里的物品",
    "状态": "生命值、血量、健康、战斗状态",
    "在线": "有哪些玩家在线",
}
_INFO_PROMPT = (
    "你是《风暴海岸》的游戏查询匹配器。根据玩家的口语表达或提问，原样输出唯一匹配项的 command。"
    "可查询自己当前的游戏信息或现场可读物。询问牌子上的字意为读取木牌，"
    "询问随身物品意为查看背包，询问剩余血量意为查看状态。仅输出命令原文并保留空格，"
    "不直接回答问题。要求改变游戏状态、多个意图、否定、闲聊、"
    "隐私或与查询无关时只输出无。当前行动为"
)
_LOCAL_LOCATION = re.compile(
    r"(?:请问|能否告诉我|告诉我)?(?:我|我们)?(?:现在|此刻|目前|正)?(?:身处|位于|所在|在|处在)"
    r"(?:何处|何地|哪儿|哪里|哪|什么地方|哪一处|哪个地方|什么位置)(?:啊|呀|呢|吗)?"
)
_LOCAL_IDENTITY = re.compile(
    r"(?:请问|告诉我)?我(?:在这段冒险中|这次|现在|到底)?(?:是谁|叫什么名字|叫什么|的名字是什么|"
    r"扮演的?是什么角色|的角色叫什么)(?:啊|呀|呢|吗)?"
)
_SIGN_CONTENT = re.compile(
    r"(?:请问|告诉我)?(?:这|那)?(?:块|个)?(?:木牌|路牌|告示牌|牌子)(?:上面?|里)?"
    r"(?:(?:写|刻)(?:着|了|的|有)?(?:是|些)?(?:什么|啥)(?:字|内容)?|(?:的)?内容是什么)(?:啊|呀|呢)?"
)


def exact_readback(transcript):
    """Only the two unambiguous, local glasses questions, including split ASR."""
    words = re.sub(r"[\s，。？！、,.!?]", "", transcript)
    return words in ("我是谁", "我在哪", "我在哪里", "我在哪儿")


def result_fields(transcript, choice):
    # Older clients understand only command. Never put a local query there.
    if choice in _QUERIES:
        return {"transcript": transcript, "command": "", "query": _QUERIES[choice]}
    return {"transcript": transcript, "command": choice}


def classify(transcript: str, actions: list[str]) -> str:
    """Offer at most one suggestion. The glasses still validate the live menu."""
    if not _valid_text(transcript, STREAM_TEXT_LIMIT):
        return ""
    compact = re.sub(r'[\s，。？！、,.!?"“”‘’「」]', "", transcript)
    sign = re.search(r"(?:木牌|路牌|告示牌|牌子).*(?:写|刻|内容|字)", compact)
    if _INFO.search(compact) or sign:
        # Never retry a rejected question with the broader action menu.
        if (_PRIVATE.search(compact) or _INFO_BLOCK.search(compact)
                or _VETO.search(compact.replace("能不能", "").replace("可不可以", ""))):
            return ""
        # A trailing, standalone question about the player can follow a
        # long description. Never isolate an action or discard a late veto.
        sentences = [s.strip() for s in re.split(r"[。！？.!?]", transcript) if s.strip()]
        if len(sentences) > 1 and not sign:
            last = sentences[-1].replace(" ", "")
            if _LOCAL_LOCATION.fullmatch(last):
                return "查询地点"
            if _LOCAL_IDENTITY.fullmatch(last):
                return "查询角色"
        if sign:
            if "读 木牌" not in actions:
                return ""
            matched = _match(transcript, ["读 木牌"], {"读 木牌": "查询当前木牌上的文字内容"}, _INFO_PROMPT)
            return matched or ("读 木牌" if _SIGN_CONTENT.fullmatch(compact) else "")
        matched = _match(transcript, list(_INFO_COMMANDS), _INFO_COMMANDS, _INFO_PROMPT)
        # Keep unambiguous local facts available during a model outage and
        # prevent a contradictory guess from sending a different command.
        if _LOCAL_LOCATION.fullmatch(compact):
            return "查询地点"
        if _LOCAL_IDENTITY.fullmatch(compact):
            return "查询角色"
        return matched
    if _skip(transcript):
        return ""
    available = dict.fromkeys(a for a in actions if isinstance(a, str) and a in _WORLD)
    commands = [*available, *_COMMON][:64]
    # An embedded or unavailable request must not be reinterpreted as a
    # different action by the model. Keep question marks and inner punctuation.
    words = _request(re.sub(r"[。！.!]$", "", re.sub(r"\s", "", transcript)))
    matches = [cmd for cmd, pattern in _DIRECT.items() if pattern.search(words)]
    if matches:
        if len(matches) != 1 or not _DIRECT[matches[0]].fullmatch(words):
            return ""
        return matches[0] if matches[0] in commands else ""
    return _match(transcript, commands, _ALIASES, _PROMPT)


def _match(transcript, commands, aliases, prompt):
    key = os.environ.get("MINIMAX_API_KEY", "").strip()
    if not key:
        return ""
    menu = [{"command": c, "aliases": aliases.get(c, "")} for c in commands]
    model = os.environ.get("MINIMAX_MODEL") or "MiniMax-M3"
    options = ({"thinking": {"type": "disabled"}} if model == "MiniMax-M3"
               else {"reasoning_effort": "low", "reasoning_split": True})
    body = json.dumps({
        "model": model, "stream": False, **options,
        "messages": [
            {"role": "system", "content": prompt + json.dumps(menu, ensure_ascii=False)},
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
