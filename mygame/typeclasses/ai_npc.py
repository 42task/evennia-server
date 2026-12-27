"""The tutorial inn's AI barkeep, with one private conversation per character."""

import os
import re

from twisted.internet import reactor
from twisted.internet.defer import TimeoutError, inlineCallbacks

from evennia import DefaultRoom, create_object
from evennia.contrib.rpg.llm import LLMNPC
from evennia.objects.models import ObjectDB

from typeclasses.objects import ObjectParent
from world import deepseek
from world.localize import LABELS


PERSONA = (
    "你是临河客栈的掌柜，热心、风趣，爱给冒险者倒麦酒，打烊后研究一种叫「软件开发」的魔法。"
    "楼上还剩一间临河的客房，每晚三十文。只说一两句自然的简体中文台词。"
    "地名、指令和称呼都必须用中文，不夹英文、不加旁白、引号或说话人。"
    "客人可以从远处传音。记住客人自报的名字，没说过就称客官。"
    "先回答客人所问。只有客人主动问路时，才根据当前位置给出一个下一步指令。"
    "从虚空大厅输入「教学」到序章，输入「开始」到风暴海崖。"
    "在海崖「爬树」找到小路，往「北」到临河客栈外，「进店」入内。"
    "客栈里输入「取武器」可从木桶取兵器。「出店」再往「南」回到海崖，「东」上吊桥。"
    "过桥要继续往「东」走。其他地点可用「看」观察，用「提示」了解玩法。"
    "不能真的扣钱、订房、给物品、移动玩家或执行命令。不知道的事就坦白说不知道。"
)
PLACES = {name: row[1] for row in LABELS.values() for name in row[:2]}
# Keep a model echo of a legacy map label or route usable on the Chinese map.
_DIRECTIONS = {
    old.lower(): new for old, new, *_ in LABELS.values()
}
_DIRECTIONS.update({
    "begin": "开始", "climb tree": "爬树", "north": "北", "south": "南",
    "east": "东", "west": "西", "get weapon": "取武器", "look": "看",
    "help": "帮助", "read sign": "读木牌", "inventory": "背包",
})
_LEGACY_WORD = re.compile(
    r"(?<![a-z0-9_])(" + "|".join(map(re.escape, sorted(_DIRECTIONS, key=len, reverse=True)))
    + r")(?![a-z0-9_])", re.IGNORECASE | re.ASCII
)


class Innkeeper(ObjectParent, LLMNPC):
    """Private dialogue keeps a remote reply out of unrelated rooms."""

    def at_object_creation(self):
        super().at_object_creation()
        self.db.desc = (
            "掌柜笑眯眯地擦着一只锡杯，账本里夹了半张画着海崖的小地图。"
            "输入 |w掌柜 今晚还有空房吗？|n 和他聊聊。"
        )

    def at_new_arrival(self, character):
        character.msg("掌柜向你招了招手。输入 |w掌柜 有什么趁手的武器？|n 可以私聊。")

    @inlineCallbacks
    def at_talked_to(self, speech, character):
        if character.ndb.innkeeper_busy:
            character.msg("掌柜还在琢磨你上一句话，稍等片刻。")
            return
        if speech in ("/clear", "清空记忆", "清空对话", "忘记对话"):
            character.ndb.innkeeper_history = []
            character.msg("已清空你与掌柜的本地对话记忆。")
            return
        if len(speech) > 500:
            character.msg("掌柜一次最多听 500 个字，请分开说。")
            return
        key = deepseek.api_key()
        if not key:
            if os.getenv("EVENNIA_PRODUCTION") == "1":
                character.msg("掌柜指了指地图：“客官，我正忙着记账。输入「看」查附近的出口，输入「提示」看看下一步怎么走。”")
            else:
                character.msg("请在本机运行「配置掌柜密钥.command」，保存后再试。请勿在游戏里输入密钥。")
            return

        # Only send a known location, not account names, room contents or other players' chat.
        place = PLACES.get(character.location.key, "远处") if character.location else "远处"
        history = character.ndb.innkeeper_history or []
        turn = {"role": "user", "content": speech}
        messages = [{"role": "system", "content": f"{PERSONA} 客人当前在{place}。"}, *history, turn]
        character.ndb.innkeeper_busy = True
        thinking = reactor.callLater(self.thinking_timeout, character.msg, "掌柜放下锡杯，想了想……")
        try:
            answer = yield deepseek.reply(messages, key)
            answer = _LEGACY_WORD.sub(lambda m: _DIRECTIONS[m[0].lower()], answer)
        except deepseek.ChatError as exc:
            character.msg(str(exc))
            return
        except TimeoutError:
            character.msg("掌柜这次没能及时回复，请稍后再试。")
            return
        finally:
            if thinking.active():
                thinking.cancel()
            character.ndb.innkeeper_busy = False

        # Keep six successful exchanges in RAM. A rejected turn never enters the history.
        character.ndb.innkeeper_history = [
            *history, turn, {"role": "assistant", "content": answer},
        ][-12:]
        safe_text = answer.translate(str.maketrans("|$\x1b", "｜＄ ")).strip("「」“”")
        prefix = "掌柜说" if character.location == self.location else "掌柜传音"
        character.msg(f"|y{prefix}|n“{safe_text}”", from_obj=self)


def ensure_innkeeper():
    """Populate the existing inn once, even across reloads. Never create a new room."""
    npc = Innkeeper.objects.filter(db_key="掌柜").first()
    if npc:
        return npc
    room = ObjectDB.objects.filter(db_key__in=LABELS[17][:2], db_location__isnull=True).first()
    if not isinstance(room, DefaultRoom):
        return None
    return create_object(Innkeeper, key="掌柜", location=room, home=room, aliases=["innkeeper", "老板"])
