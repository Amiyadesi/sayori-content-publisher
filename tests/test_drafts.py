import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
import unittest
from unittest.mock import patch

from studio import drafts


SRT = """1
00:00:00,100 --> 00:00:02,000
开头

2
00:00:10,000 --> 00:00:12,000
脚步停下

3
00:00:12,300 --> 00:00:15,000
为什么影子却还在走？

4
00:00:16,000 --> 00:00:18,100
原来的脚步再来一次
"""

SAMPLE = {
    "title": "我停了，影子还在走", "titleEN": "Why did my echo keep moving?",
    "zh": "溯", "en": "Retrace", "fact": "回声重走原来的路线", "factEN": "It repeats my route.",
    "ask": "你会怎么做？", "askEN": "How would you use it?", "trade": "还要验证",
    "cn": "https://example.org/cn", "url": "https://example.org/en", "sub": SRT,
    "shot": "internal notes", "edit": {"x": "private manual draft"}, "cookie": "DO NOT SEND",
}


class DraftTest(unittest.TestCase):
    def test_offline_all(self):
        with patch.object(drafts, "_chat", side_effect=AssertionError):
            rows = drafts.generate(SAMPLE, [*drafts.TARGETS, "x"], use_ai="false")
        self.assertEqual([v["platform"] for v in rows], list(drafts.TARGETS))
        for row in rows:
            self.assertEqual(set(row), {"title", "text", "platform", "notes"})
            self.assertTrue(row["text"])
            self.assertNotIn("internal", row["text"])
            self.assertNotIn("DO NOT SEND", row["text"])
        by_platform = {v["platform"]: v for v in rows}
        self.assertIn("Retrace", by_platform["bilibili_video"]["title"])
        self.assertTrue(by_platform["bilibili_video"]["text"].startswith(SAMPLE["cn"]))
        self.assertIn("It repeats", by_platform["youtube_video"]["text"])
        self.assertNotIn("https://", by_platform["xiaohongshu"]["text"])
        self.assertEqual(by_platform["bluesky"]["title"], "")

    def test_incomplete(self):
        sample = drafts.generate({"title": "题目", "sub": SRT}, ["youtube_video"])[0]
        self.assertIn("还在走", sample["text"])
        self.assertIn("翻译", sample["notes"])
        self.assertNotIn("-->", sample["text"])
        sample = drafts.generate({"title": "未验证", "cn": SAMPLE["cn"]}, ["bilibili_video"])[0]
        self.assertFalse(sample["text"])
        self.assertIn("补充", sample["notes"])
        self.assertRaises(drafts.DraftError, drafts.generate, {"title":"题目"}, ["blog"], True)

    def test_bad_inputs(self):
        for invalid in [None, ["missing"], [], "x", [1]]:
            self.assertRaises(drafts.DraftError, drafts.generate, SAMPLE, invalid)
        for key, value in (("cn", "http://localhost/"), ("url", "https://user:pw@example.org"),
                           ("url", "https://blog.sayori.org/posts/%73ayori-diary/"),
                           ("fact", "https://diary.sayori.org/"), ("fact", "api_key=abc123")):
            self.assertRaises(drafts.DraftError, drafts.generate, {key: value}, ["github"])
        self.assertRaises(drafts.DraftError, drafts.generate, {"fact": "@everyone"}, ["discord"])
        for d in [0, -1, None, True, float("inf"), float("nan")]:
            self.assertRaises(drafts.DraftError, drafts.plan, SAMPLE, d)
        self.assertIn("未自动截断", drafts.generate({"factEN":"abc"*150}, ["x"])[0]["notes"])

    def test_endpoints(self):
        with patch.dict(os.environ, {"SAYORI_AI_MODEL": "model", "SAYORI_AI_KEY": ""}):
            for url in ["", "http://localhost.invalid", "http://other.example/",
                        "https://bob:pw@example.org", "https://example.org/v1?t=bad",
                        "http://127.0.0.1:bad/v1", "https://api.example.org/v1"]:
                os.environ["SAYORI_AI_BASE_URL"] = url
                self.assertFalse(drafts.configured())
            for url in ["http://[::1]:1234/v1", "http://localhost:11434/v1/"]:
                os.environ["SAYORI_AI_BASE_URL"] = url
                self.assertTrue(drafts.configured())
            os.environ.update(SAYORI_AI_BASE_URL="https://example.org/v1", SAYORI_AI_KEY="fake")
            self.assertTrue(drafts.configured())

    def test_ai_data_boundary(self):
        response = {"drafts": [{"platform":"x","title":"","text":"A puzzle."}]}
        with patch.object(drafts, "_chat", return_value=response) as chat:
            rows = drafts.generate(SAMPLE, ["reddit", "x"], True)
        sent = json.dumps(chat.call_args.args[1])
        for token in ("DO NOT SEND", "private manual draft", "internal notes", "example.org", "reddit"):
            self.assertNotIn(token, sent)
        self.assertEqual(rows[1]["text"], "A puzzle.\n\nhttps://example.org/en")
        with patch.object(drafts, "_chat", side_effect=AssertionError):
            self.assertIn("提纲", drafts.generate(SAMPLE, ["reddit"], True)[0]["notes"])

    def test_no_control_or_invented_links(self):
        row = {"platform":"x","title":"","text":"Draft"}
        for bad in [dict(row, publish_allowed=True), dict(row, platform="reddit"),
                    dict(row, text="https://fake.example/"), dict(row, text="<b>draft</b>"),
                    dict(row, text="x"*20_001), dict(row, title=6)]:
            with patch.object(drafts, "_chat", return_value={"drafts": [bad]}):
                self.assertRaises(drafts.DraftError, drafts.generate, SAMPLE, ["x"], True)

    def test_plan(self):
        self.assertEqual(drafts.plan(SAMPLE, 24)["ranges"], [[9.2, 19.3]])
        self.assertEqual(drafts.plan(SAMPLE, 14.7)["ranges"], [[9.2, 14.7]])
        with patch.object(drafts, "_chat", side_effect=AssertionError):
            for raw in ["no timecode", "00:99:20,000 --> 00:00:02,000\n为什么", ""]:
                self.assertEqual(drafts.plan({"sub":raw}, 8, True)["ranges"], [[0,8]])
        with patch.object(drafts, "_chat", return_value={"spans": [[1, 1], [2, 2], [3, 3]]}):
            self.assertEqual(drafts.plan(SAMPLE, 20, True)["ranges"], [[0,3.2], [9.2,16.2]])
        for bad in [[[0, 1]], [[4, 5]], [[2, 3],[1, 2]], [[None, 1]], [[True, 4]]]:
            with patch.object(drafts, "_chat", return_value={"spans": bad}):
                self.assertRaises(drafts.DraftError, drafts.plan, SAMPLE, 30, True)


class LocalModelTest(unittest.TestCase):
    def test_real_loopback_connection(self):
        # This is a disposable in-process fixture. No provider or account is contacted.
        seen = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                prompt = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append((self.path, prompt))
                if len(seen) == 1:
                    self.send_response(307)
                    self.send_header("Location", "/never")
                    self.end_headers()
                else:
                    result = {"choices":[{"message":{"content":json.dumps({"spans":[[2,3]]})}}]}
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(json.dumps(result).encode())
        with HTTPServer(("127.0.0.1",0),Handler) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}/v1/"
                with patch.dict(os.environ,dict(SAYORI_AI_BASE_URL=base,SAYORI_AI_MODEL="test",
                                                SAYORI_AI_KEY="never-log-this-key")):
                    with self.assertRaises(drafts.DraftError) as err:
                        drafts.plan(SAMPLE, 20, True)
                    self.assertNotIn("never-log-this-key", str(err.exception))
                    self.assertEqual(len(seen), 1)
                    self.assertEqual(drafts.plan(SAMPLE, 20, True)["ranges"], [[9.2, 16.2]])
                    self.assertEqual(seen[-1][0], "/v1/chat/completions")
                    self.assertNotIn("never-log-this-key", json.dumps(seen))
            finally:
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    unittest.main()
