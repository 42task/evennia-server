"""Evennia LLM characters for the tutorial world."""

from evennia import DefaultRoom, create_object
from evennia.contrib.rpg.llm import LLMNPC
from evennia.objects.models import ObjectDB

from typeclasses.objects import ObjectParent
from world.dialogue import DeepSeekDialogue
from world.localize import LABELS
from world.story_links import send_hint


class DeepSeekNPC(DeepSeekDialogue, ObjectParent, LLMNPC):
    """Subclass and set persona for new, local-only NPCs."""


class Innkeeper(DeepSeekNPC):
    """The innkeeper can also receive a traveller's message from afar."""

    remote_chat = True
    story_speaker = "innkeeper"
    waiting_cue = dict(event="thinking", animation="set_down_cup", emotion="thoughtful")
    quiet_cue = dict(event="map", animation="point_map")
    waiting_line = "掌柜放下锡杯，想了想……"
    quiet_line = "掌柜指了指地图：“客官，我正忙着记账。输入「看」查附近的出口，输入「提示」看看下一步怎么走。”"
    quiet_commands = ("看", "提示")
    persona = (
        "你是临河客栈的掌柜，热心、风趣，爱给冒险者倒麦酒，打烊后研究一种叫「软件开发」的魔法。"
        "楼上还剩一间临河的客房，每晚三十文。地名、指令和称呼都必须用中文。"
        "客人可以从远处传音。记住客人自报的名字，没说过就称客官。"
        "先回答客人所问。只有客人主动问路时，才根据当前位置给出一个下一步指令。"
        "从虚空大厅输入「教学」到序章，输入「开始」到风暴海崖。"
        "在海崖「爬树」找到小路，往「北」到临河客栈外，「进店」入内。"
        "客栈里输入「取武器」可从木桶取兵器。「出店」再往「南」回到海崖，「东」上吊桥。"
        "过桥要继续往「东」走。其他地点可用「看」观察，用「提示」了解玩法。"
    )

    def at_object_creation(self):
        super().at_object_creation()
        self.db.desc = (
            "掌柜笑眯眯地擦着一只锡杯，账本里夹了半张画着海崖的小地图。"
            "输入 |w掌柜 今晚还有空房吗？|n 和他聊聊。"
        )

    def at_new_arrival(self, character):
        send_hint(character, "掌柜向你招了招手。输入 |w掌柜 有什么趁手的武器？|n 可以私聊。",
                  "掌柜 有什么趁手的武器？",
                  coast_story=self.dialogue_story(character, "welcome", animation="wave", emotion="friendly"))


def create_innkeeper(room, **kwargs):
    return create_object(
        Innkeeper, key="掌柜", location=room, home=room, aliases=["innkeeper", "老板"], **kwargs
    )


def ensure_innkeeper(location=None):
    """Prefer the local coast's innkeeper. Only backfill the public inn."""
    if location and (instance_key := location.db.storm_key):
        npc = Innkeeper.objects.get_by_tag(instance_key, category="storm_region").first()
        if npc:
            return npc
    npc = Innkeeper.objects.filter(db_key="掌柜").exclude(db_tags__db_category="storm_region").first()
    if npc:
        return npc
    room = ObjectDB.objects.filter(
        db_key__in=LABELS[17][:2], db_location__isnull=True
    ).exclude(db_tags__db_category="storm_region").first()
    if not isinstance(room, DefaultRoom):
        return None
    return create_innkeeper(room)
