"""Exercise the same private descriptors used by the deployed RTC worker."""
import os
from multiprocessing import Pipe
from pathlib import Path
from queue import SimpleQueue
import subprocess
import sys
from threading import Barrier
import unittest
from unittest.mock import patch

from speech import matcher


class MatcherTests(unittest.TestCase):
    def test_conversation_reaches_supervisor_and_falls_back_without_model(self):
        line = "旁白：海风也在向你问好。#wave"
        with patch.object(matcher, "_links", SimpleQueue()), \
                patch.object(matcher.text, "classify", return_value=line) as classify:
            with matcher.channels() as fds:
                # Duplicate the client descriptor just as a worker subprocess would.
                with matcher.Connection(os.dup(fds[0])) as client:
                    matcher._links.put(client)
                    self.assertEqual(matcher.classify("你好", ["爬树"], storytelling=True, conversation=True), line)
                    classify.assert_called_once_with("你好", ["爬树"], storytelling=True, conversation=True)
                    self.assertIs(matcher._links.get_nowait(), client)
            classify.return_value = ""
            self.assertEqual(matcher.classify("你好", ["爬树"], storytelling=True, conversation=True), "")
            classify.assert_called_with("你好", ["爬树"], allow_model=False, storytelling=True, conversation=True)

    def test_isolated_worker_matches_concurrent_turns(self):
        runtime = Path(__file__).resolve().parents[1] / "runtime"
        with patch.object(sys, "path", [str(runtime), *sys.path]):
            from runtime import entrypoint

        worker = """
from concurrent.futures import ThreadPoolExecutor
import os
from speech import matcher
assert not any(name in os.environ for name in
               ('DEEPSEEK_API_KEY', 'EVENNIA_DB_PASSWORD', 'EVENNIA_SECRET_KEY'))
matcher.connect()
with ThreadPoolExecutor(2) as pool:
    a = pool.submit(matcher.classify, '借这棵老树登高望远', ['爬树'])
    b = pool.submit(matcher.classify, '我还有多少血？', ['进店'])
    assert a.result() == '爬树' and b.result() == '状态'
assert matcher.classify('爬到大树上去', ['爬树']) == '爬树'
assert matcher.classify('爬到大树上去', ['进店']) == ''
assert matcher.classify('掌柜，帮我爬树', ['爬树']) == ''
"""
        launch = subprocess.Popen

        def start(args, **kwargs):
            self.assertEqual(args[-1], "speech.server")
            self.assertEqual(len(kwargs["pass_fds"]), 2)
            kwargs["stderr"] = subprocess.PIPE
            return launch([sys.executable, "-B", "-c", worker], **kwargs)

        barrier = Barrier(2, timeout=3)

        def match(phrase, choices, *_):
            barrier.wait()
            self.assertEqual(os.getenv("DEEPSEEK_API_KEY"), "mock")
            if "登高" in phrase:
                self.assertIn("爬树", choices)
                return "爬树"
            self.assertNotIn("爬树", choices)
            return "状态"

        with patch.dict(os.environ, DEEPSEEK_API_KEY="mock", EVENNIA_SECRET_KEY="mock",
                        EVENNIA_DB_PASSWORD="mock"), patch.object(subprocess, "Popen", start), \
                patch.object(matcher.text, "_match", side_effect=match) as model:
            with entrypoint.start_speech() as child:
                _, errors = child.communicate(timeout=12)
                self.assertEqual(child.returncode, 0, errors)
            self.assertEqual(model.call_count, 2)

    def test_late_reply_cannot_move_another_player(self):
        links = SimpleQueue()
        with patch.object(matcher, "_links", links), patch.object(matcher, "_WAIT_SECONDS", 0.01), \
                patch.object(matcher.text, "_match") as model:
            parent, child = Pipe()
            with parent, child:
                links.put(child)
                self.assertEqual(matcher.classify("登高望远", ["爬树"]), "")
                self.assertTrue(parent.poll(1))
                parent.recv_bytes()
                self.assertEqual(matcher.classify("我还有多少血", ["爬树"]), "")
                self.assertEqual(matcher.classify("爬到大树上去", ["爬树"]), "爬树")
                parent.send_bytes("爬树".encode())
                self.assertIs(links.get(timeout=1), child)
                self.assertFalse(child.poll())
                model.assert_not_called()
