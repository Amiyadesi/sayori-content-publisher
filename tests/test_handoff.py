"""Studio integration without platform requests or model calls."""
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
import io
import unittest
import os
import tempfile
import json

import desk
from studio.store import Desk


class Handoff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = Desk(tmp.name)
        self.src = self.app.inbox / "测试.mp4"
        self.src.write_bytes(b'local')
        self.src.with_suffix(".txt").write_text("已经发生的事", encoding="utf8")
        self.src.with_suffix(".source.json").write_text(json.dumps({
            "title": "折返", "titleEN": "Return", "factEN": "I went back",
            "shot": "keep-me-local", "publish_allowed": True, "rev": 123}),
            encoding="utf8")
        self.j = self.app.get(self.app.scan(force=True)[0])

    def test_import_no_commands(self):
        j = self.j
        self.assertNotIn("publish_allowed", j["source"])
        self.assertEqual(j["rev"], 0)
        self.assertEqual(j["title"], "折返")
        self.assertEqual(j["drafts"]["youtube_video"]["text"], "I went back")
        self.assertFalse(self.app.history())
        self.assertEqual(self.app.scan(force=True), [])

    def test_only_timeline_from_editor(self):
        j = self.j
        self.app.out(j).mkdir(parents=True)
        j["analysis"] = dict(frames=[], duration=12, timeline="timeline.csv")
        with ZipFile(io.BytesIO(self.app.edit_kit(j))) as z:
            self.assertEqual(z.namelist(), ["READ-ME.md"])
            self.assertNotIn("keep-me-local", z.read("READ-ME.md").decode())
        plan = dict(clip=j["id"], rev=0, ranges=[[1.5, 5]], notes="留一点停顿")
        self.assertEqual(self.app.proposal(j,plan)["ranges"], [[1.5,5]])
        for change in [dict(ranges=[[-1,5]]), dict(ranges=[[1,13]]),
                       dict(clip="other"), dict(rev=7), dict(confirm=True)]:
            with self.assertRaises(ValueError):
                self.app.proposal(j,{**plan,**change})
        self.assertEqual(j["cuts"], [])

    def test_publishing_private_input_blocked(self):
        target = "bilibili_video"
        self.j["drafts"][target]["text"] = "api_key=" + "example"
        with self.assertRaises(ValueError):
            self.app.package(self.j)
        with self.assertRaises(ValueError):
            self.app.save(self.app.get(self.j["id"]),self.j)

    def test_feedback_requires_post_and_preserves_zero(self):
        p = "bilibili_video"
        data = dict(job=self.j["id"],platform=p,window="d7",views=100,likes=0)
        with self.assertRaises(ValueError):
            self.app.feedback(data)
        self.app.confirm_manual(self.j,p,"https://example.org/clip")
        self.app.feedback(data)
        self.app.feedback(dict(job=self.j["id"],platform=p,window="d7",feedback=3))
        item, = self.app.recent()
        self.assertEqual([item[k] for k in ("views","likes","feedback","minutes")],[100,0,3,None])
        self.assertEqual(len(self.app.metrics_csv().decode().splitlines()),3)
        self.assertIn("3 条有效反馈", self.app.snapshot()["ideas"][0]["reason"])
        with self.assertRaises(ValueError):
            self.app.feedback(dict(data,minutes=-3))

    def test_backup_does_not_import_private_notes_or_authority(self):
        backup={"schema":"amiya-desk-1","state":{"docs":[]},"posts":[{
            "id":"test","title":"守望","platform":"bilibili_video","min":18,
            "snaps":{"2":{"feed":0,"views":42,"memo":"private"},
                     "7":{"fans":2,"play":1,"wish":0},"28":{"proof":"private"}}}]}
        self.app.import_old(backup)
        self.app.import_old(backup)
        items={x["window"]:x for x in self.app.recent()}
        self.assertEqual(set(items),{"d2","d7"})
        self.assertEqual(items["d7"]["plays"],1)
        self.assertEqual(items["d2"]["feedback"],0)
        self.assertNotIn(b"private",self.app.metrics_csv())
        self.assertEqual(len(self.app.metrics_csv().decode().splitlines()),3)
        self.assertFalse(self.app.history())

    def test_csv_opt_in_once(self):
        for name in ("other.csv","metrics-one.csv"):
            (self.app.inbox/name).write_text("标题,播放量\n"+name+",45", encoding="utf8")
        self.app.scan(force=True)
        self.assertFalse(self.app.recent())
        self.app.configure({"targets":["x"],"auto":True})
        self.app.scan(force=True)
        self.app.scan(force=True)
        one, = self.app.recent()
        self.assertEqual(one["title"],"metrics-one.csv")
        self.assertEqual(len(self.app.metrics_csv().decode().splitlines()),2)

    def test_isolated_credentials(self):
        home = self.app.home
        (home/"data").mkdir()
        (home/"local.env").write_text("SAYORI_YOUTUBE_CLIENT_ID=one\nSAYORI_INBOX=\n",encoding="utf8")
        (home/"data"/"youtube.env").write_text("SAYORI_LIVE=1\nSAYORI_YOUTUBE_REFRESH_TOKEN=two",encoding="utf8")
        with patch.object(desk,"ROOT",home),patch.dict(os.environ,{},clear=True):
            desk.settings()
            self.assertEqual(dict(os.environ),{"SAYORI_YOUTUBE_CLIENT_ID":"one"})

    def test_rss_timeout_does_not_discard_prior_results(self):
        self.app.configure(dict(targets=["x"],auto=False,sources=["blog"]))
        with patch("studio.collect.collect",return_value={"items":[],"errors":["blog · 网络连接失败"]}):
            self.app.refresh(["blog"])
        before = self.app.prefs()["last"]
        self.app.configure(dict(targets=["youtube_video"],auto=True,sources=["blog"]))
        self.assertGreater(before,0)
        self.assertEqual(before,self.app.prefs()["last"])

if __name__=="__main__":
    unittest.main()
