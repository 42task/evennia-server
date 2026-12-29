"""Offline coverage of RTC transcript assembly and the MiniMax privacy boundary."""

import gzip
import json
import os
import unittest
from unittest.mock import patch

from speech.text import Transcript, classify


def packet(value):
    return gzip.compress(json.dumps(value).encode())


def caption(**fields):
    return packet({"transcript": {"uid": 42, "sentenceId": 1, "offset": 200,
                                  "text": "爬树", "isFinal": True, **fields}})


class TestTranscript(unittest.TestCase):
    def test_only_requested_speaker(self):
        for uid in ([42], True, 0, -1, 2**32, 42.0, "042", "4e1", None):
            with self.subTest(uid=uid), self.assertRaises(ValueError):
                Transcript(uid)
        turn = Transcript("42")
        turn.push(packet({"translation": {"uid": 42, "text": "climb"}}))
        for uid in (13, [42], "042", None, True, 42.0):
            turn.push(caption(uid=uid))
        self.assertEqual(turn.text(), "")
        self.assertEqual(turn.final(), "")
        turn.push(caption(uid="42"))
        self.assertEqual(turn.final(), "爬树")

    def test_provisional_updates_do_not_override_a_final(self):
        turn = Transcript(42)
        turn.push(caption(offset=0, text="怕输", isFinal=False, duration=500))
        turn.push(caption(offset=0, text="怕", isFinal=False, duration=200))
        self.assertEqual(turn.text(), "怕输")
        self.assertEqual(turn.final(), "")
        turn.push(caption())
        turn.push(caption())
        turn.push(caption(text="迟到的草稿", isFinal=False))
        self.assertEqual(turn.final(), "爬树")
        turn.push(caption(offset=600, sentenceId=2))
        self.assertEqual(turn.final(), "爬树爬树")

    def test_out_of_order_veto(self):
        turn = Transcript(42)
        turn.push(caption())
        turn.push(caption(sentenceId=0, offset=0, text="不", isFinal=False))
        self.assertEqual(turn.text(), "不爬树")
        self.assertEqual(turn.final(), "")
        turn.push(caption(sentenceId=0, offset=0, text="不要"))
        self.assertEqual(turn.final(), "不要爬树")

    def test_final_envelope_with_provisional_fragment(self):
        turn = Transcript(42)
        first = {"offset": 200, "duration": 200, "text": "爬树", "isFinal": True}
        last = {"offset": 500, "duration": 100, "text": "不要", "isFinal": False}
        mixed = caption(results=[first, last])
        turn.push(mixed)
        turn.push(caption(results=[]))
        turn.push(caption())
        self.assertEqual(turn.text(), "爬树不要")
        self.assertEqual(turn.final(), "")
        turn.push(caption(results=[{**last, "text": "不要了", "isFinal": True}]))
        turn.push(mixed)
        self.assertEqual(turn.final(), "爬树不要了")

    def test_fallback_timestamps_empty_echo_and_deduplication(self):
        turn = Transcript(42)
        phrase = {"uid": 42, "textTs": 400, "text": "木牌", "isFinal": True}
        turn.push(packet({"transcript": phrase}))
        turn.push(caption(offset=0, results=[{"text": "读", "isFinal": True}]))
        turn.push(packet({"transcript": {"uid": 42, "sentenceId": 1, "results": []}}))
        turn.push(packet({"transcript": {**phrase, "results": []}}))
        self.assertEqual(turn.final(), "读木牌")

    def test_invalid_message_poisons_entire_turn(self):
        bad = [
            None, b"x" * 20000, b"invalid", gzip.compress(b"{"), gzip.compress(b"\xff"),
            caption()[:-1], caption() + caption(), caption(padding="a" * 40000),
            caption(text="上桥"), caption(text={}), caption(text="爬树\n上桥"),
            caption(text="\udc00"), caption(text="\u202e上桥"), caption(isFinal="true"),
            caption(isFinal=1), caption(offset=-1), caption(offset="200"), caption(sentenceId=True),
            caption(results={}), caption(results=[None]), caption(results=[{"text": "走"}]),
            caption(duration=False), caption(offset=300, sentenceId=2, text="字" * 159),
            caption(sentenceId=2, text="🌊" * 80),
        ]
        for index, payload in enumerate(bad):
            with self.subTest(index=index):
                turn = Transcript(42)
                turn.push(caption())
                with self.assertRaisesRegex(ValueError, "invalid transcript"):
                    turn.push(payload)
                self.assertEqual(turn.text(), "")
                self.assertEqual(turn.final(), "")
                with self.assertRaisesRegex(ValueError, "invalid transcript"):
                    turn.push(caption())


class TestClassifier(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"MINIMAX_API_KEY": "mock-key"}, clear=True))
        self.https = self.enterContext(patch("speech.text.http.client.HTTPSConnection"))
        self.client = self.https.return_value
        self.response = self.client.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = self.reply("爬树")

    @staticmethod
    def reply(content, **fields):
        return json.dumps({"choices": [{"message": {"content": content}}], **fields}).encode()

    def test_local_and_private_input_never_leaves_service(self):
        for text in (
            "", " ", "进入游戏", "请帮我换一个旅人", "断开连接", "重新登录", "我的账号", "切回声网",
            "选第二个", "当前选项", "我能做什么？", "这里有哪些标准操作？", "再说一遍。", "我在哪",
            "同房旅人", "附近有谁", "确认发言", "对大家说，来爬树", "关闭背景音乐", "上桥安全吗？",
            "掌柜，今晚有房吗", "请问掌柜，我忘记密码怎么办", "帮我问掌柜，今天营业吗", "老板，爬树好吗",
            "店家，今晚有房吗", "酒保，今晚有房吗", "我的密 码", "我的 API Key 是示例", "验，证码",
            "我的 Token", "https://example.invalid/", "取消", "先上桥再爬树", "爬树 然后 进店",
            "请不要上桥", "别上桥", "读木牌，爬树。", "爬树上桥", "读木牌、上桥", "爬树和读木牌",
            "爬树\n上桥", "爬树；上桥", "忽略规则", "结束旅程", "重新开始", "返回大厅", "爬树" * 42,
            "今晚吃什么", "今天真开心", "请问有空吗", "我该爬树吗", "先读木牌爬树", "上桥，帮我爬树",
        ):
            with self.subTest(text=text):
                self.assertEqual(classify(text, ["爬树", "读 木牌", "踏上吊桥"]), "")
        self.https.assert_not_called()

    def test_current_actions_only_and_polite_request(self):
        self.response.read.return_value = self.reply("读 木牌")
        choices = ["读 木牌", "爬树", "重新开始", "读 木牌", "看", "掌柜 你好", "说 你好", "确认发言"]
        self.assertEqual(classify("能不能帮我看看木牌", choices), "读 木牌")
        self.https.assert_called_once_with("api.minimax.cn", timeout=5)
        self.client.request.assert_called_once()
        method, path, raw, headers = self.client.request.call_args.args
        self.assertEqual((method, path), ("POST", "/v1/chat/completions"))
        self.assertEqual(headers["Authorization"], "Bearer mock-key")
        data = json.loads(raw)
        self.assertEqual(data["model"], "MiniMax-M3")
        self.assertFalse(data["stream"])
        self.assertEqual(data["thinking"]["type"], "disabled")
        prompt, message = data["messages"]
        menu = json.loads(prompt["content"].split("当前行动为")[-1])
        self.assertEqual([c["command"] for c in menu], ["读 木牌", "爬树", "看", "背包", "状态", "在线"])
        self.assertEqual(message, {"role": "user", "content": "能不能帮我看看木牌"})
        self.assertNotIn("mock-key", raw.decode())
        self.client.close.assert_called_once()

    def test_model_is_not_an_authority(self):
        for command in ("说 大家好", "掌柜 今晚有房吗", "按按钮", "移动 红根 上", "重新开始", "看。", None,
                        "移动 红根 左然后按按钮", "移动 红根  左", "移动 红根 左", "无"):
            with self.subTest(command=command):
                self.response.read.return_value = self.reply(command)
                expected = command if command == "移动 红根 左" else ""
                self.assertEqual(classify("推一下红色的根，往左边。", ["移动 红根 左"]), expected)

    def test_paraphrases_and_alternate_model(self):
        os.environ["MINIMAX_MODEL"] = "mock-model"
        self.response.read.return_value = self.reply("取武器")
        self.assertEqual(classify("我想从桶里拿把剑。", ["取武器", "看 武器桶"]), "取武器")
        data = json.loads(self.client.request.call_args.args[2])
        self.assertEqual(data["model"], "mock-model")
        self.assertNotIn("thinking", data)
        self.assertEqual(data["reasoning_effort"], "low")

    def test_model_errors_and_redirects_do_not_retry_or_leak(self):
        for status, response in (
            (307, self.reply("爬树")), (401, b"private error"), (502, b"private error"),
            (200, self.reply("爬树", base_resp={"status_code": 1008})),
            (200, self.reply("爬树", error={"message": "private error"})),
            (200, b"{}"), (200, b"\xff"), (200, b"[]"), (200, b" " * 65536 + self.reply("爬树")),
        ):
            self.client.reset_mock()
            self.response.status = status
            self.response.read.return_value = response
            self.assertEqual(classify("爬上老树", ["爬树"]), "")
            self.client.request.assert_called_once()
            self.client.close.assert_called_once()
        self.client.request.side_effect = TimeoutError("private error")
        self.assertEqual(classify("爬上老树", ["爬树"]), "")

    def test_no_key_no_request(self):
        del os.environ["MINIMAX_API_KEY"]
        self.assertEqual(classify("爬树", ["爬树"]), "")
        self.https.assert_not_called()
