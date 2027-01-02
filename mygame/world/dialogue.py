"""Private, opt-in dialogue shared by Evennia characters and tutorial monsters."""

import os
import re

from evennia.utils.ansi import strip_ansi
from twisted.internet import reactor
from twisted.internet.defer import TimeoutError, inlineCallbacks

from world import deepseek
from world.localize import LABELS
from world.story_links import send_hint


PLACES = {name: row[1] for row in LABELS.values() for name in row[:2]}
# Make old tutorial labels usable with the Chinese commands.
_DIRECTIONS = {row[0].lower(): row[1] for row in LABELS.values()}
_DIRECTIONS.update({
    "begin": "开始", "climb tree": "爬树", "north": "北", "south": "南",
    "east": "东", "west": "西", "get weapon": "取武器", "look": "看",
    "help": "帮助", "read sign": "读木牌", "inventory": "背包",
})
_LEGACY_WORD = re.compile(
    r"(?<![a-z0-9_])(" + "|".join(map(re.escape, sorted(_DIRECTIONS, key=len, reverse=True)))
    + r")(?![a-z0-9_])", re.IGNORECASE | re.ASCII
)
_RULES = (
    "用一两句简体中文台词回复，不加旁白或说话人。保持自己的角色，海崖上的旅人把传递问答的力量叫作潮汐神谕。"
    "你只能说话，不能执行指令或改变游戏状态。不要声称已发放物品、移动玩家、"
    "完成交易或改变战斗结果。不知道的事就说不知道。"
)


def item_refusal(item, line, event):
    """Only the inn's weapon barrel has an authored line from the keeper."""
    if item.db.rack_id == "rack_barrel":
        speech = strip_ansi(line).partition("「")[2].removesuffix("」")
        if speech:
            return dict(kind="dialogue", role="npc", speaker="innkeeper", name="掌柜",
                        delivery="nearby", event="refuse", speech=speech, outcome="failure",
                        animation="shake_head")
    return dict(kind="result", event=event, outcome="failure")


class DeepSeekDialogue:
    """Mixin for talkable NPCs. Never add this to the player character class."""

    persona = "你是风暴海崖的一名旅人。"
    remote_chat = False
    waiting_line = "对方沉吟片刻……"
    quiet_line = "对方沉默地望向远方。"
    quiet_commands = ()
    story_speaker = None
    waiting_cue = dict(event="thinking")
    quiet_cue = dict(event="quiet")
    reply_event = "talking"

    def dialogue_story(self, character, event, speech=None, **cues):
        story = dict(kind="dialogue" if speech else "narration", role="npc",
                     speaker=self.story_speaker or self.key, name=self.key, event=event,
                     delivery="nearby" if self.location == character.location else "remote", **cues)
        if speech:
            story["speech"] = speech
        return story

    def can_talk_to(self, character):
        if self.has_account or not self.location or self.db.is_dead:
            return False
        return self.remote_chat or (
            self.location == character.location and self.access(character, "view")
        )

    @inlineCallbacks
    def at_talked_to(self, speech, character):
        if not self.can_talk_to(character):
            character.msg("对方不在这里。")
            return
        if character.ndb.dialogue_busy:
            character.msg("上一句话还没得到答复，稍等片刻。")
            return
        histories = character.ndb.npc_history or {}
        if speech in ("/clear", "清空记忆", "清空对话", "忘记对话"):
            histories.pop(self.id, None)
            character.ndb.npc_history = histories
            character.msg(f"已清空你与{self.key}的本地对话记忆。")
            return
        if len(speech) > 500:
            character.msg("一次最多说 500 个字，请分开说。")
            return
        key = deepseek.api_key()
        if not key:
            if os.getenv("EVENNIA_PRODUCTION") == "1":
                # The fixed fallback lines use outer “…” around the spoken words.
                words = strip_ansi(self.quiet_line).partition("“")[2].removesuffix("”")
                send_hint(character, self.quiet_line, *self.quiet_commands,
                          coast_story=self.dialogue_story(character, speech=words, **self.quiet_cue))
            else:
                character.msg("请在本机运行「配置掌柜密钥.command」，保存后再试。请勿在游戏里输入密钥。")
            return

        # No account fields, other players' messages or arbitrary room descriptions.
        place = PLACES.get(character.location.key, "远处") if character.location else "远处"
        history = histories.get(self.id, [])
        turn = {"role": "user", "content": speech}
        # Preserve Evennia's per-instance prompt_prefix convention for builders.
        persona = self.db.prompt_prefix or self.persona
        prompt = f"{persona}{_RULES} 客人当前在{place}。"
        messages = [{"role": "system", "content": prompt}, *history, turn]
        character.ndb.dialogue_busy = True
        pending = reactor.callLater(getattr(self, "thinking_timeout", 2), character.msg,
                                    self.waiting_line,
                                    coast_story=self.dialogue_story(character, **self.waiting_cue))
        try:
            deepseek.reserve(character.account)
            answer = yield deepseek.reply(messages, key)
        except deepseek.ChatError as exc:
            character.msg(str(exc))
            return
        except TimeoutError:
            character.msg(f"{self.key}这次没能及时回复，请稍后再试。")
            return
        finally:
            if pending.active():
                pending.cancel()
            character.ndb.dialogue_busy = False

        # A monster may have moved or been defeated while awaiting the reply.
        if not self.can_talk_to(character):
            character.msg("对方已经离开，话音消散在风里。")
            return
        answer = _LEGACY_WORD.sub(lambda m: _DIRECTIONS[m[0].lower()], answer)
        answer = re.sub(r"deep\s*seek|深度求索", "潮汐神谕", answer, flags=re.I)
        histories[self.id] = [*history, turn, {"role": "assistant", "content": answer}][-12:]
        character.ndb.npc_history = histories
        safe_text = answer.translate(str.maketrans("|$\x1b", "｜＄ ")).strip("「」“”")
        action = "说" if character.location == self.location else "传音"
        # The glasses pick a narrator from trusted message metadata. Names and
        # quoted chat from another player never select the innkeeper's voice.
        options = {"npc_voice": "keeper"} if self.remote_chat and self.key == "掌柜" else None
        character.msg(f"|y{self.key}{action}|n“{safe_text}”", from_obj=self, options=options,
                      coast_story=self.dialogue_story(character, self.reply_event, safe_text))
