"""Offline coverage of game actions and the MiniMax privacy boundary."""

import json
import os
import unittest
from unittest.mock import patch

from speech.text import classify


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

    def test_direct_requests_work_without_a_model(self):
        del os.environ["MINIMAX_API_KEY"]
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
