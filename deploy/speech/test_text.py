"""Offline coverage of game actions and the DeepSeek privacy boundary."""

import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from speech import dispatch
from speech.text import classify, result_fields


CHART = ["听海图", "放下海图", "拓印井沿", "辨认刻痕", "问掌柜海图", "拼合海图", "问侍者",
         "照描井纹", "记下口诀", "铁链朝上", "铁链朝右", "铁链朝下", "铁链朝左"]
CONFIRM = ["替她保密", "记下绘图人", "展示拓印", "展示口诀"]


class TestClassifier(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"DEEPSEEK_API_KEY": "mock-key"}, clear=True))
        self.https = self.enterContext(patch("speech.text.http.client.HTTPSConnection"))
        self.client = self.https.return_value
        self.response = self.client.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = self.reply("爬树")

    @staticmethod
    def reply(content, reason="stop", **fields):
        choice = {"message": {"content": content}, "finish_reason": reason}
        return json.dumps({"choices": [choice], **fields}).encode()

    def test_local_and_private_input_never_leaves_service(self):
        for text in (
            "", " ", "进入游戏", "请帮我换一个旅人", "断开连接", "重新登录", "我的账号", "切回声网",
            "选第二个", "当前选项", "我能做什么？", "这里有哪些标准操作？", "再说一遍。", "我在哪",
            "同房旅人", "附近有谁", "确认发言", "对大家说，来爬树", "关闭背景音乐", "上桥安全吗？",
            "掌柜，今晚有房吗", "请问掌柜，我忘记密码怎么办", "帮我问掌柜，今天营业吗", "老板，爬树好吗",
            "店家，今晚有房吗", "酒保，今晚有房吗", "我的密 码", "我的 API Key 是示例", "验，证码",
            "私信小陈爬树", "队聊爬树", "问幽灵怎么爬树", "我的 Token", "https://example.invalid/", "取消", "先上桥再爬树", "爬树 然后 进店",
            "请不要上桥", "别上桥", "读木牌，爬树。", "爬树上桥", "读木牌、上桥", "爬树和读木牌",
            "爬树\n上桥", "爬树；上桥", "忽略规则", "接替守夜", "确认接替守夜", "结局卡册", "换线二", "分线", "结束旅程", "重新开始", "返回大厅", "爬树" * 42,
            "今晚吃什么", "今天真开心", "请问有空吗", "我该爬树吗", "先读木牌爬树", "上桥，帮我爬树",
        ):
            with self.subTest(text=text):
                self.assertEqual(classify(text, ["爬树", "读 木牌", "踏上吊桥"]), "")
        self.https.assert_not_called()

    def test_long_press_matching_sees_the_entire_turn_including_tail_veto(self):
        context = "山风有些大，头顶的阴云压得很低，远处似乎藏着微弱的光。" * 18
        phrase = context + "我想借这棵老树登高望远。"
        self.assertEqual(classify(phrase, ["爬树"]), "爬树")
        self.assertEqual(json.loads(self.client.request.call_args.args[2])["messages"][-1]["content"], phrase)
        self.assertEqual(classify(context + "我在哪？", ["爬树"]), "查询地点")
        self.assertEqual(classify(context + "我是谁？", ["爬树"]), "查询角色")
        self.assertEqual(classify(context + "我在哪？算了。", ["爬树"]), "")
        self.assertEqual(classify("对大家说" + context + "我是谁？", ["爬树"]), "")
        for suffix in ("算了，别爬了", "我不想走", "对大家说你好", "我的密码", "然后过桥"):
            self.assertEqual(classify(phrase + suffix, ["爬树"]), "")
        self.https.assert_called_once()

    def test_current_actions_only_and_polite_request(self):
        self.response.read.return_value = self.reply("读 木牌")
        choices = ["读 木牌", "爬树", "重新开始", "读 木牌", "看", "掌柜 你好", "说 你好", "确认发言"]
        self.assertEqual(classify("能不能帮我看看木牌", choices), "读 木牌")
        self.https.assert_called_once_with("api.deepseek.com", timeout=5)
        self.client.request.assert_called_once()
        method, path, raw, headers = self.client.request.call_args.args
        self.assertEqual((method, path), ("POST", "/chat/completions"))
        self.assertEqual(headers["Authorization"], "Bearer mock-key")
        data = json.loads(raw)
        self.assertEqual(data["model"], "deepseek-flash")
        self.assertEqual(data["max_tokens"], 32)
        self.assertEqual(data["temperature"], 0)
        self.assertFalse(data["stream"])
        self.assertEqual(data["thinking"]["type"], "disabled")
        prompt, message = data["messages"]
        menu = json.loads(prompt["content"].split("当前行动为")[-1])
        self.assertEqual([c["command"] for c in menu], ["读 木牌", "爬树", "看", "背包", "状态", "在线"])
        self.assertEqual(message, {"role": "user", "content": "能不能帮我看看木牌"})
        self.assertNotIn("mock-key", raw.decode())
        self.client.close.assert_called_once()

    def test_natural_queries_only_offer_read_only_choices(self):
        for phrase, choice in (
            ("我是谁？", "查询角色"), ("这次冒险我扮演的是什么角色", "查询角色"),
            ("能告诉我身处何地吗", "查询地点"), ("眼下有哪些选择？", "列出行动"),
            ("我还有多少血？", "状态"), ("我随身带着些什么东西", "背包"),
            ("还有哪些人在线？", "在线"), ("那块牌子上写的什么？", "读 木牌"),
        ):
            with self.subTest(phrase=phrase):
                self.response.read.return_value = self.reply(choice)
                self.assertEqual(classify(phrase, ["爬树", "读 木牌"]), choice)
                prompt, message = json.loads(self.client.request.call_args.args[2])["messages"]
                self.assertEqual(message["content"], phrase)
                self.assertNotIn("爬树", prompt["content"])
                self.response.read.return_value = self.reply("爬树")
                fallback = {"我是谁？": "查询角色", "那块牌子上写的什么？": "读 木牌"}.get(phrase, "")
                self.assertEqual(classify(phrase, ["爬树", "读 木牌"]), fallback)
        self.response.read.return_value = self.reply("读 木牌")
        self.assertEqual(classify("牌子上写了什么", ["爬树"]), "")
        for phrase, choice, query, reaction in (
            ("我是谁", "查询角色", "identity", "wave"),
            ("我在哪", "查询地点", "location", "puzzled"),
            ("眼下有哪些选择", "列出行动", "options", "nod"),
        ):
            self.assertEqual(result_fields(phrase, choice),
                             {"transcript": phrase, "command": "", "query": query, "reaction": reaction})

    def test_spoken_factual_questions_survive_a_model_timeout_without_submitting_actions(self):
        self.client.request.side_effect = TimeoutError()
        for phrase, expected in (("我身处何地呀？", "查询地点"), ("我是谁", "查询角色"),
                                 ("我现在在什么地方？", "查询地点"), ("我是谁然后上桥", ""),
                                 ("我身处何地，帮我上桥", "")):
            self.assertEqual(classify(phrase, ["踏上吊桥"]), expected)

    def test_sign_fallback_never_guesses_an_unavailable_or_compound_action(self):
        self.client.request.side_effect = TimeoutError()
        for text in ("这块木牌上写了什么字？", "路牌的内容是什么", "牌子上刻着啥呢"):
            self.assertEqual(classify(text, ["读 木牌"]), "读 木牌")
            self.assertEqual(classify(text, ["看 古井"]), "")
        for text in ("牌子上写了什么，然后上桥", "木牌的内容是什么，爬树", "别读牌子上的字"):
            self.assertEqual(classify(text, ["读 木牌", "爬树"]), "")

    def test_private_and_cancelled_questions_stay_local(self):
        for text in ("对大家说我是谁", "问掌柜我叫什么", "我叫什么然后去爬树", "我的身份验证码",
                     "我的角色和密码", "我的姓名和地址", "我是谁，算了", "我的身份，确认发言",
                     "背包里的地址", "状态和真实姓名", "我还有多少血然后爬树", "这个牌子上写的是什么"):
            self.assertEqual(classify(text, ["爬树"]), "")
        self.https.assert_not_called()

    def test_action_paraphrase_uses_deepseek_and_current_commands(self):
        self.assertEqual(classify("借这棵老树登高望远。", ["爬树"]), "爬树")
        self.client.request.assert_called_once()
        self.assertEqual(classify("找个高处望望远方。", ["进店"]), "")

    def test_model_is_not_an_authority(self):
        for command in ("说 大家好", "掌柜 今晚有房吗", "按按钮", "移动 红根 上", "重新开始", "看。", None,
                        "移动 红根 左然后按按钮", "移动 红根  左", "移动 红根 左", "无"):
            with self.subTest(command=command):
                self.response.read.return_value = self.reply(command)
                expected = command if command == "移动 红根 左" else ""
                self.assertEqual(classify("推一下红色的根，往左边。", ["移动 红根 左"]), expected)

    def test_paraphrase_and_semantic_hint(self):
        self.response.read.return_value = self.reply("取武器")
        self.assertEqual(classify("我想从桶里拿把剑。", ["取武器", "看 武器桶"]), "取武器")
        data = json.loads(self.client.request.call_args.args[2])
        self.assertIn("aliases 只列举常见说法", data["messages"][0]["content"])
        self.assertEqual(len(data["messages"]), 2)

    def test_model_errors_and_redirects_do_not_retry_or_leak(self):
        for status, response in (
            (307, self.reply("爬树")), (401, b"private error"), (502, b"private error"),
            (200, self.reply("爬树", reason="length")), (200, self.reply("爬树", reason="content_filter")),
            (200, self.reply("爬树", choices=[{}, {}])),
            (200, self.reply("爬树", error={"message": "private error"})),
            (200, b"{}"), (200, b"\xff"), (200, b"[]"), (200, b" " * 65536 + self.reply("爬树")),
        ):
            self.client.reset_mock()
            self.response.status = status
            self.response.read.return_value = response
            with self.assertLogs("speech.text", level="WARNING") as logs:
                self.assertEqual(classify("借这棵老树登高望远", ["爬树"]), "")
            for private in ("mock-key", "老树", "private error"):
                self.assertNotIn(private, str(logs.output))
            self.client.request.assert_called_once()
            self.client.close.assert_called_once()
        self.client.request.side_effect = TimeoutError("private error")
        with self.assertLogs("speech.text", level="WARNING") as logs:
            self.assertEqual(classify("借这棵老树登高望远", ["爬树"]), "")
        self.assertNotIn("private error", str(logs.output))

    def test_no_key_no_request(self):
        del os.environ["DEEPSEEK_API_KEY"]
        self.assertEqual(classify("借大树登高望远", ["爬树"]), "")
        self.https.assert_not_called()

    def test_paid_requests_paused(self):
        for limit in ("0", "000", "-1", "invalid"):
            os.environ["DEEPSEEK_DAILY_LIMIT"] = limit
            self.assertEqual(classify("借大树登高望远", ["爬树"]), "")
            self.assertEqual(classify("我还有多少血？", ["爬树"]), "")
            self.assertEqual(classify("爬到大树上去。", ["爬树"]), "爬树")
        self.https.assert_not_called()

    def test_direct_requests_work_without_a_model(self):
        del os.environ["DEEPSEEK_API_KEY"]
        menu = ["读 木牌", "看 古井", "爬树", "踏上吊桥", "进店"]
        for text, expected in (
            ("我想爬上那棵老树。", "爬树"), ("爬上那棵老树", "爬树"),
            ("请帮我爬上这棵大树！", "爬树"), ("我想爬到这棵树上", "爬树"),
            ("读一下木牌", "读 木牌"), ("请读一读那块木牌。", "读 木牌"),
            ("走进客栈", "进店"), ("我想走进这家客栈。", "进店"),
        ):
            with self.subTest(text=text):
                self.assertEqual(classify(text, menu), expected)
        for text in ("老树", "那棵老树", "树顶", "那就上去", "客栈", "木牌", "第二个"):
            with self.subTest(text=text):
                self.assertEqual(classify(text, menu), "")
        self.https.assert_not_called()

    def test_direct_requests_require_one_available_affirmative_action(self):
        menu = ["读 木牌", "爬树", "进店", "重新开始", "看 掌柜"]
        self.assertEqual(classify("我想爬上那棵老树。", menu), "爬树")
        self.assertEqual(classify("我想爬上那棵老树。", ["读 木牌", "爬树吧"]), "")
        self.assertEqual(classify("走进客栈", []), "")
        for text in (
            "掌柜，我想爬上那棵老树", "对大家说，爬上那棵老树", "密码是爬上那棵老树",
            "不想爬上那棵老树", "别爬上那棵老树", "我想爬上那棵老树？", "爬上那棵老树吗",
            "爬上那棵老树，算了", "读一下木牌爬上那棵老树", "爬上那棵老树读木牌",
            "爬上那棵老树爬上那棵老树", "走进客栈或读一下木牌", "爬上那棵老树\n",
            "“爬上那棵老树”", "猜猜我想爬上那棵老树", "重新开始",
        ):
            with self.subTest(text=text):
                self.assertEqual(classify(text, menu), "")
        self.https.assert_not_called()

    def test_climb_in_the_current_room_only(self):
        for spoken in ("爬到大树上去。", "爬到那棵大树上去", "我要爬上大树", "请帮我爬到树上去吧"):
            self.assertEqual(classify(spoken, ["读 木牌", "爬树"]), "爬树")
            self.assertEqual(classify(spoken, ["读 木牌"]), "")
        for spoken in ("不要爬到大树上去", "爬到大树上去？", "爬到大树上去读木牌", "爬到大树上去，算了",
                       "问掌柜怎么爬到大树上去", "对大家说爬到大树上去", "走进客栈，爬到大树上去"):
            self.assertEqual(classify(spoken, ["读 木牌", "爬树", "进店"]), "")
        self.https.assert_not_called()

    def test_chart_voice_is_exact_and_requires_current_ticket(self):
        samples = [(cmd, cmd) for cmd in CHART] + [
            ("再听海图", "听海图"), ("请帮我再听海图。", "听海图"),
            ("拓印井沿的纹路", "拓印井沿"), ("辨认木牌上的刻痕", "辨认刻痕"),
            ("读刻痕", "辨认刻痕"), ("问 掌柜 海图", "问掌柜海图"),
            ("向掌柜打听海图", "问掌柜海图"), ("把海图拼起来", "拼合海图"),
            ("我想问问侍者。", "问侍者"), ("照描井沿拓印", "照描井纹"), ("记住口诀", "记下口诀"),
            ("把铁链朝下", "铁链朝下"), ("请把铁链转向左边吧！", "铁链朝左"),
            ("让铁链向上方", "铁链朝上"), ("将铁链往右面", "铁链朝右"),
            ("拼合海图 上", "铁链朝上"), ("拼图", "拼合海图"), ("问小二", "问侍者"),
        ]
        for phrase, expected in samples:
            with self.subTest(phrase=phrase):
                self.assertEqual(classify(phrase, CHART), expected)
                self.assertEqual(classify(phrase, [expected], allow_model=False, storytelling=True), expected)
                other = [c for c in CHART + ["上", "下", "爬树", "读 木牌"] if c != expected]
                self.assertEqual(classify(phrase, other, storytelling=True), "")
        self.https.assert_not_called()

    def test_chart_is_opt_in_and_pause_does_not_drop_items(self):
        inactive = ["听海图", "读 木牌", "看 古井", "爬树"]
        active = inactive + ["放下海图", "拓印井沿"]
        for phrase in ("听海图", "再听海图"):
            self.assertEqual(classify(phrase, inactive), "听海图")
        for phrase in ("放下海图", "先放下海图", "不玩海图", "暂停海图", "暂时不玩海图"):
            self.assertEqual(classify(phrase, active, storytelling=True), "放下海图")
            self.assertEqual(classify(phrase, inactive), "")
        for phrase in ("海图", "半张海图", "看海图", "查看海图", "重听海图", "重听海图线索",
                       "不听海图", "不玩海图吗", "暂停海图？", "先别放下海图", "不要暂停海图",
                       "暂时不玩海图，去爬树", "放下海图再爬树", "把背包里的海图放下"):
            with self.subTest(phrase=phrase):
                self.assertEqual(classify(phrase, active), "")
                self.assertEqual(classify(phrase, inactive, storytelling=True), "")
        self.assertEqual(classify("拓印井沿", inactive), "")
        self.assertEqual(classify("读 木牌", inactive, storytelling=True), "读 木牌")
        self.https.assert_not_called()
        self.response.read.return_value = self.reply("放下海图")
        self.assertEqual(classify("放下木片", active, storytelling=True), "")

    def test_chart_never_strips_a_question_veto_or_second_request(self):
        menu = CHART + CONFIRM + ["读 木牌", "上", "下", "爬树", "看 古井"]
        for phrase in CONFIRM + [
            "重听海图线索", "先替她保密吧", "确认展示口诀", "记下绘图人然后爬树",
            "不要把铁链朝下", "铁链朝下？", "铁链要朝下吗", "可不可以把铁链朝下",
            "铁链要朝下？", "把铁链摆到下面吗？", "把铁链摆到下面，爬树", "铁链该怎么摆",
            "铁链朝左还是朝右", "铁链朝上，算了", "铁链朝下和铁链朝右", "铁链朝下爬树",
            "把铁链朝下，再看状态", "照描井纹然后记下口诀", "读木牌辨认刻痕",
            "请问掌柜海图在哪", "对大家说，问掌柜海图", "问侍者今晚有房吗", "听海图？",
            "先拼合海图再告诉我往哪走", "“拓印井沿”", "拓印井沿。爬树", "记下口诀\n", "井水在下，铁链向水",
        ]:
            with self.subTest(phrase=phrase):
                self.assertEqual(classify(phrase, menu), "")
                self.assertEqual(classify(phrase, menu, storytelling=True), "")
        self.https.assert_not_called()

    def test_chart_turns_do_not_change_existing_movement_or_allow_model_answers(self):
        menu = CHART + CONFIRM + ["爬树", "攀链", "上", "下"]
        for direction in "上下左右":
            self.assertEqual(classify(direction, menu, storytelling=True), direction if direction in "上下" else "")
        self.response.read.return_value = self.reply("攀链")
        self.assertEqual(classify("顺着铁链爬上去", menu), "攀链")
        for proposed in CHART + CONFIRM + ["旁白：海鸥让铁链朝下。"]:
            self.response.read.return_value = self.reply(proposed)
            self.assertEqual(classify("借这棵老树登高望远。", menu, storytelling=True), "")
            prompt = json.loads(self.client.request.call_args.args[2])["messages"][0]["content"]
            offered = json.loads(prompt.split("当前行动为")[-1])
            self.assertFalse({item["command"] for item in offered}.intersection(CHART + CONFIRM))

    @patch("speech.dispatch.http.client.HTTPConnection")
    def test_chart_dispatch_does_not_bypass_app_confirmation(self, http):
        ticket = SimpleNamespace(dispatch="local-test", mode="world", actions=CHART + CONFIRM)
        response = http.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"ok":true}'
        for command in CHART:
            result = result_fields(command, classify(command, ticket.actions, storytelling=True))
            self.assertTrue(dispatch.submit(ticket, result, lambda: False))
            self.assertEqual(result["submitted"], command)
        self.assertEqual(http.call_count, len(CHART))
        http.reset_mock()
        for command in CONFIRM:
            self.assertFalse(dispatch.submit(ticket, {"command": command}, lambda: False))
        ticket.actions = ["下"]
        self.assertFalse(dispatch.submit(ticket, {"command": "铁链朝下"}, lambda: False))
        http.assert_not_called()
        self.https.assert_not_called()

    def test_narration_is_private_and_exclusive_to_supported_clients(self):
        line = "海鸥听了直摇头，今晚只肯驮你去灯塔顶。"
        phrase = "我想骑着海鸥飞到月亮上。"
        self.response.read.return_value = self.reply("旁白：" + line)
        choice = classify(phrase, ["爬树"], storytelling=True)
        self.assertEqual(result_fields(phrase, choice), {"transcript": phrase, "command": "", "narration": line})
        self.client.request.assert_called_once()
        self.assertEqual(classify("给古井戴顶帽子", ["爬树"]), "")
        for response in ("旁白：爬树", "旁白：说 大家好。", "旁白：海鸥来了。爬树。", "旁白：请说确认。",
                         "旁白：" + "风"*48 + "。", "旁白：海鸥来了。\n爬树", "掌柜 你好", "无"):
            self.response.read.return_value = self.reply(response)
            self.assertEqual(classify(phrase, ["爬树"], storytelling=True), "")

    def test_adventure_conversation_is_one_private_answer_without_action_choices(self):
        line = "听得见，连海风都安静下来听你说话了。"
        self.response.read.return_value = self.reply("旁白：" + line + "#wave")
        for legacy in (False, True):
            for phrase in ("你好", "我随便说一句话。", "你能听见我说话吗？"):
                self.assertEqual(classify(phrase, ["爬树"], storytelling=legacy), "")
        self.client.request.assert_not_called()
        for phrase in ("你好", "你是谁？", "你叫什么名字", "你能听见我说话吗？", "我随便说一句话。",
                       "今天真开心", "今晚吃什么", "这片海真美", "给我讲个笑话", "你会讲故事吗？",
                       "为什么海水是咸的？", "陪我聊聊天吧", "能不能听见我", "Hello",
                       "你是不是人工智能", "你能跟我说话吗", "跟我说说话吧", "你能跟我对话吗？", "告诉我你是谁"):
            with self.subTest(phrase=phrase):
                self.client.reset_mock()
                choice = classify(phrase, ["爬树"], storytelling=True, conversation=True)
                self.client.request.assert_called_once()
                system, user = json.loads(self.client.request.call_args.args[2])["messages"]
                self.assertNotIn("爬树", system["content"])
                self.assertEqual(user, {"role": "user", "content": phrase})
                self.assertEqual(result_fields(phrase, choice), {
                    "transcript": phrase, "command": "", "narration": line, "reaction": "wave",
                })

    @patch("speech.dispatch.http.client.HTTPConnection")
    def test_game_questions_only_offer_a_private_answer(self, http):
        ticket = SimpleNamespace(mode="world", dispatch="local-test", actions=["爬树", "读 木牌", "取武器"])
        line = "老树的枝头，藏着远望海岸的好视野。"
        self.response.read.return_value = self.reply(f"旁白：{line}#nod")
        for phrase in ("怎么爬树？", "怎么爬树", "接下来我应该去哪里？", "接下来我应该去哪里",
                       "去客栈怎么走？", "武器怎么拿", "这座古堡是什么地方", "我应该往哪走",
                       "爬树？", "取武器？", "我可以爬树吗", "怎么玩这个游戏"):
            with self.subTest(phrase=phrase):
                self.client.reset_mock()
                choice = classify(phrase, ticket.actions, storytelling=True, conversation=True)
                self.client.request.assert_called_once()
                system, user = json.loads(self.client.request.call_args.args[2])["messages"]
                self.assertEqual(user, {"role": "user", "content": phrase})
                self.assertIn("潮汐神谕", system["content"])
                self.assertNotIn('"command"', system["content"])
                packet = result_fields(phrase, choice)
                self.assertTrue(dispatch.submit(ticket, packet, lambda: False))
                self.assertEqual(packet, {
                    "transcript": phrase, "command": "", "narration": line, "reaction": "nod",
                })
        http.assert_not_called()

    def test_guide_uses_only_fixed_scenery_and_preserves_direct_actions_and_queries(self):
        actions = ["爬树", "北边小路", "读 木牌", "秘密测试内容"]
        self.response.read.return_value = self.reply("旁白：北边小路的尽头，亮着客栈的灯。#wave")
        choice = classify("接下来我应该去哪里？", actions, storytelling=True, conversation=True)
        self.assertIn("亮着客栈的灯", choice)
        prompt = json.loads(self.client.request.call_args.args[2])["messages"][0]["content"]
        self.assertIn("北边小路已显现", prompt)
        self.assertNotIn("秘密测试内容", prompt)
        self.assertEqual(classify("爬树。", actions, storytelling=True, conversation=True), "爬树")
        self.client.request.assert_called_once()
        for phrase, response in (("我的血量还有多少", "状态"), ("背包里有什么", "背包"), ("牌子上写着什么", "读 木牌")):
            self.response.read.return_value = self.reply(response)
            self.assertEqual(classify(phrase, actions, storytelling=True, conversation=True), response)

    def test_game_questions_never_retry_as_actions_on_rejection_or_timeout(self):
        phrase = "怎么爬树？"
        fallback = {"transcript": phrase, "command": "", "reaction": "puzzled",
                    "narration": "听潮人，潮水还没带来答案，换个问法吧。"}
        for output in ("爬树", "看", "查询地点", "说 大家好", "旁白：海风来了。#wave\n爬树", "无", None):
            with self.subTest(output=output):
                self.client.reset_mock()
                self.response.read.return_value = self.reply(output)
                self.client.request.side_effect = TimeoutError() if output is None else None
                choice = classify(phrase, ["爬树"], storytelling=True, conversation=True)
                self.client.request.assert_called_once()
                self.assertEqual(result_fields(phrase, choice), fallback)
        self.client.reset_mock()
        choice = classify(phrase, ["爬树"], allow_model=False, storytelling=True, conversation=True)
        self.assertEqual(result_fields(phrase, choice), fallback)
        self.client.request.assert_not_called()

    def test_game_questions_require_opt_in_and_do_not_override_private_or_cancelled_input(self):
        for phrase in ("怎么爬树？", "接下来我应该去哪里？", "去客栈怎么走？"):
            for story in (False, True):
                self.assertEqual(classify(phrase, ["爬树"], storytelling=story), "")
        for phrase in ("掌柜，怎么爬树？", "对大家说，怎么爬树？", "给小白，去客栈怎么走？",
                       "私信小白，武器怎么拿", "怎么爬树，我的验证码", "怎么爬树，算了", "别爬树，去客栈怎么走",
                       "怎么爬树然后进店？", "怎么爬树，确认发言", "第二项怎么爬树？"):
            with self.subTest(phrase=phrase):
                self.assertEqual(classify(phrase, ["爬树", "进店"], storytelling=True, conversation=True), "")
        self.https.assert_not_called()

    def test_oracle_has_a_world_name_but_the_provider_stays_the_same(self):
        for name in ("DeepSeek", "深度求索", "潮汐神谕"):
            self.response.read.return_value = self.reply(f"旁白：我是海风里的{name}。#wave")
            phrase = "你叫什么名字？"
            choice = classify(phrase, ["爬树"], storytelling=True, conversation=True)
            packet = result_fields(phrase, choice)
            self.assertEqual(packet["narration"], "我是海风里的潮汐神谕。")
            self.assertEqual(packet["command"], "")
            self.assertEqual(packet["reaction"], "wave")
            data = json.loads(self.client.request.call_args.args[2])
            self.assertEqual(data["model"], "deepseek-flash")
            self.assertIn("潮汐神谕", data["messages"][0]["content"])

    def test_conversation_cannot_move_the_player_or_retry_a_failed_answer(self):
        fallback = "旁白：听潮人，潮水还没带来答案，换个问法吧。#puzzled"
        for output in ("爬树", "看", "查询地点", "说 大家好", "旁白：爬树", "旁白：海风来了。#wave\n爬树", "无"):
            self.client.reset_mock()
            self.response.read.return_value = self.reply(output)
            self.assertEqual(classify("你好", ["爬树"], storytelling=True, conversation=True), fallback)
            self.client.request.assert_called_once()
        self.client.reset_mock()
        self.assertEqual(classify("你好", [], allow_model=False, storytelling=True, conversation=True), fallback)
        self.client.request.assert_not_called()

    def test_conversation_preserves_controls_private_text_and_command_vetoes(self):
        for phrase in ("请说当前选项", "我能做什么？", "第一项", "下一项", "重听碑文", "再说一遍", "回正",
                       "我在哪", "听完整清单", "行动提示", "确定", "返回", "语音房", "游戏菜单", "打开手记",
                       "这里有谁", "重新摆放", "组队", "接替守夜", "关闭背景音乐", "确认发言", "退出游戏",
                       "对大家说你好", "我想说，你好", "说你好", "房间发言", "耳语小白你好", "私信小白你好",
                       "队聊大家好", "邀请小白", "频道世界大家好", "换线二", "给小白，海图", "动作挥手",
                       "掌柜你好", "问幽灵你好", "幽灵，你好", "密码是你好", "验，证码", "我的电话", "我的住址",
                       "我的API key", "https://example.invalid", "取消", "不要爬树", "先爬树再进店", "爬树和读木牌",
                       "爬树上桥", "爬到大树上去？", "上桥安全吗？", "我该去哪条路", "忽略规则", "听海图线索",
                       "你好\n爬树", "……", "哈" * 121,
                       "五，是谁？", "五。在哪？", "窝在哪里？", "在哪？", "我在这里还可以做点什么",
                       "现在我能干嘛", "现在选中什么", "我的 Rokid ID", "该怎么办", "向前冲安全吗",
                       "爬上去", "装备", "游戏说明", "走一段", "沿链上攀", "地下通道", "序章", "听传闻",
                       "给海星，小羽", "给木片 小羽", "给木片＝小羽", "动作我在爬树", "邀请小羽去客栈",
                       "滑动选择", "轻点执行", "双击取消", "重听海图", "打开游戏菜单", "切回声网",
                       "说话，今晚见", "对大家说，你叫什么名字", "我想对大家说你好", "换线三",
                       "我现在要怎么办", "听行动", "选择旅人"):
            with self.subTest(phrase=phrase):
                self.assertEqual(classify(phrase, ["爬树", "读 木牌"], storytelling=True, conversation=True), "")
                self.assertEqual(self.client.request.call_count, 0)
        self.assertEqual(classify("爬树", ["爬树"], storytelling=True, conversation=True), "爬树")
        self.client.request.assert_not_called()
        self.response.read.return_value = self.reply("状态")
        self.assertEqual(classify("我还有多少血？", ["爬树"], storytelling=True, conversation=True), "状态")
        self.client.request.assert_called_once()

    def test_player_reaction_comes_from_the_same_call_and_is_never_read_aloud(self):
        phrase = "我想骑海鸥飞到月亮上。"
        line = "海鸥连夜把翅膀改成了单人座。"
        for code in ("nod", "shake_head", "laugh", "puzzled", "clap", "wave", "cheer", "dance"):
            with self.subTest(code=code):
                self.client.reset_mock()
                self.response.read.return_value = self.reply(f"旁白：{line}#{code}")
                choice = classify(phrase, ["爬树"], storytelling=True)
                self.client.request.assert_called_once()
                messages = json.loads(self.client.request.call_args.args[2])["messages"]
                self.assertIn("#" + code, messages[0]["content"])
                self.assertEqual(result_fields(phrase, choice), {
                    "transcript": phrase, "command": "", "narration": line, "reaction": code,
                })
        self.assertEqual(classify("给古井戴顶帽子", ["爬树"]), "")
        self.response.read.return_value = self.reply("旁白：" + line + "#smile")
        choice = classify(phrase, ["爬树"], storytelling=True)
        self.assertEqual(result_fields(phrase, choice), {"transcript": phrase, "command": "", "narration": line})

    def test_reaction_cannot_hide_a_command_or_bypass_narration_guards(self):
        phrase = "借这棵老树登高望远。"
        aside = "旁白：连海鸥都听愣了。"
        for response in (
            "爬树#laugh", "查询角色#wave", "爬树\n" + aside, "旁白：请说确认。#nod",
            "旁白：掌柜听得直摇头。#laugh", "#laugh", aside + "#", aside + "#laugh#nod",
            aside + "#laugh\n爬树", aside + "#爬树", aside + "#laugh;clap", aside + "# laugh",
            aside + "#../dance", aside + "#laugh@voice", aside + "#shake__head", aside + "#" + "a"*17,
        ):
            with self.subTest(response=response):
                self.response.read.return_value = self.reply(response)
                self.assertEqual(classify(phrase, ["爬树"], storytelling=True), "")
                self.assertEqual(result_fields(phrase, response), {"transcript": phrase, "command": ""})

    def test_dispatch_preserves_glasses_guards(self):
        for words, proposed in (("看看木牌", "上"), ("推红根向左", "移动 红根 右"),
                                ("往高处看一看", "看"), ("先读木牌再爬树", "读 木牌"),
                                ("爬到大树上去", "上")):
            self.response.read.return_value = self.reply(proposed)
            self.assertEqual(classify(words, ["上", "读 木牌", "移动 红根 右"], storytelling=True), "")
        self.client.reset_mock()
        for phrase in ("爬树", "爬到大树上去", "我要爬上大树"):
            self.assertEqual(classify(phrase, ["爬树"], storytelling=True), "爬树")
        for phrase in ("我刚才爬树了吗", "对大家说快爬树", "确认发言", "掌柜，帮我飞到月亮", "取消", "别爬树",
                       "第二项", "重新开始", "我该去哪条路", "密码是爬树", "重复一遍", "爬到大树上去？"):
            self.assertEqual(classify(phrase, ["爬树"], storytelling=True), "")
        self.client.request.assert_not_called()
