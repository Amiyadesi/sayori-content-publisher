"""Loopback-only HTTP contract with temporary state and disabled external adapters."""
import io
import json
import os
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote
from zipfile import ZipFile

from desk import LocalServer
from studio.store import Desk


class AppTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, {"SAYORI_LIVE": "0"})
        env.start()
        self.addCleanup(env.stop)
        for target in ("studio.channels.send", "studio.collect.collect", "urllib.request.urlopen"):
            guard = patch(target, side_effect=AssertionError("No external requests in HTTP tests"))
            mock = guard.start()
            self.addCleanup(guard.stop)
            self.addCleanup(mock.assert_not_called)
        self.store = Desk(Path(tmp.name) / "工作台", Path(tmp.name) / "剪映 收件箱")
        self.server = LocalServer(self.store)
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .02})
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join, 3)
        self.addCleanup(self.server.shutdown)
        self.cookie = None
        self.token = None
        headers, body = self.request("/")
        self.assertIn("text/html", headers["Content-Type"])
        self.assertNotIn(b"__SESSION__", body)
        self.assertIn(self.server.token.encode(), body)
        self.assertIn("SameSite=Strict", headers["Set-Cookie"])
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.cookie = headers["Set-Cookie"].split(";", 1)[0]
        self.token = self.server.token

    def request(self, path, data=None, expected=200, headers=None):
        defaults = {"Cookie": self.cookie}
        if data is not None:
            defaults.update({"Origin": self.server.origin, "X-Desk": self.token})
            if isinstance(data, dict):
                data = json.dumps(data, ensure_ascii=False).encode()
                defaults["Content-Type"] = "application/json"
        defaults.update(headers or {})
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            conn.request("GET" if data is None else "POST", path, body=data,
                         headers={k: v for k, v in defaults.items() if v is not None})
            response = conn.getresponse()
            body = response.read()
            self.assertEqual(response.status, expected, (path, body[:250]))
            self.assertEqual(int(response.getheader("Content-Length")), len(body))
            return response.headers, body
        finally:
            conn.close()

    def api(self, path, data=None, expected=200):
        return json.loads(self.request(path, data, expected)[1])

    def upload(self, name, payload, expected=200):
        return self.request("/api/file", payload, expected,
                            {"X-Filename": quote(name, safe=""), "Content-Type": "application/octet-stream"})

    def test_matrix_state_and_revision(self):
        headers, html = self.request('/matrix/', headers={"Cookie": None})
        self.assertIn(self.token.encode(), html)
        self.assertIn('HttpOnly', headers['Set-Cookie'])
        self.assertIn('/matrix/', self.request('/studio')[1].decode())
        for filename in ('matrix.js','art.js','engine.js','examples.js','icons.js','style.css','brand.svg'):
            self.assertTrue(self.request('/matrix/'+filename)[1])
        self.request('/matrix/../personal/topics.json', expected=404)
        self.request('/api/matrix', headers={'Cookie': None}, expected=403)
        self.assertEqual(self.api('/api/matrix'), {'rev': 0, 'data': None})
        data={'format':'sayori.matrix.1','series':['开发手记'],'pins':['bili'],'projects':[], 'samples':False}
        seed=self.store.home.parent/'personal'/'matrix-seed.json'
        seed.parent.mkdir()
        seed.write_text(json.dumps(data))
        self.assertEqual(self.api('/api/matrix')['data'],data)
        req={'rev':0,'data':data}
        self.request('/api/matrix',req,403,{'Origin':'https://outside.invalid'})
        self.request('/api/matrix',req,403,{'X-Desk':None})
        self.api('/api/matrix',{'rev':0,'data':{}},400)
        self.assertEqual(self.api('/api/matrix',req),{'rev':1})
        self.api('/api/matrix',req,400)
        self.assertEqual(self.api('/api/matrix',{'rev':1,'data':dict(data,pins=['yt'])}),{'rev':2})
        self.assertEqual(self.api('/api/matrix')['data']['pins'],['yt'])
        old=json.loads((self.store.home/'matrix.previous.json').read_text(encoding='utf-8'))
        self.assertEqual(old,{'rev':1,'data':data})

    def test_matrix_draft_and_verified_link(self):
        self.assertEqual(self.api('/api/matrixinbox'),{'jobs':[],'history':[]})
        req={'source':{'title':'二段跳','fact':'跳过两道墙','id':'matrix-jump'},
             'targets':['youtube_video','bilibili_video','blog']}
        self.request('/api/matrixdraft',req,403,{'Origin':'null'})
        doc=self.api('/api/matrixdraft',req)
        self.assertEqual(set(doc['drafts']),set(req['targets']))
        self.assertIn('跳过两道墙',doc['drafts']['blog']['text'])
        self.assertNotIn('reviews',doc)
        self.assertEqual(self.api('/api/matrixinbox'),{'jobs':[doc['id']],'history':[]})
        url='https://example.com/recorded'
        self.api('/api/manual',{'id':doc['id'],'rev':doc['rev'],'url':url,'platform':'blog'})
        history=self.api('/api/matrixinbox')['history']
        self.assertEqual([(x['status'],x['receipt']['url']) for x in history],[('manual',url)])
        self.assertIsNone(self.api('/api/matrix')['data'])


    def test_local_session(self):
        self.assertTrue(self.request("/app.js")[1])
        self.assertTrue(self.request("/style.css")[1])
        state = self.api("/api/state")
        self.assertEqual(state["jobs"], [])
        self.assertFalse(state["live"])
        self.request("/", headers={"Host": "outside.invalid"}, expected=403)
        self.request("/api/state", headers={"Cookie": None}, expected=403)
        self.request("/api/state", headers={"Origin": "https://outside.invalid"}, expected=403)
        for header in [{"Origin": None}, {"Origin": "null"}, {"Origin": "https://outside.invalid"},
                       {"X-Desk": None}, {"X-Desk": "wrong"}, {"Host": "outside.invalid"},
                       {"Sec-Fetch-Site": "cross-site"}]:
            self.request("/api/new", {"source": {"title": "不该出现"}}, 403, header)
        self.assertEqual(self.api("/api/state")["jobs"], [])

    def test_upload_scan_ranges_and_bundle(self):
        name = "手记 01"
        # The HTTP layer only transports bytes. FFmpeg tests use real videos separately.
        movie = b"0123456789"
        self.upload(name + ".mp4", movie)
        self.upload(name + ".mp4", b"NEW", 400)
        self.upload("../other.mp4", movie, 400)
        self.upload("file.exe", movie, 400)
        self.assertEqual((self.store.inbox / (name + ".mp4")).read_bytes(), movie)
        self.assertFalse((self.store.inbox.parent / "other.mp4").exists())
        self.assertFalse(list(self.store.inbox.glob(".ingest-*")))
        self.upload(name + ".txt", "回到现在，守住一样东西。".encode("utf-8-sig"))
        subtitle = "1\n00:00:00,000 --> 00:00:01,500\n再看一次"
        self.upload(name + ".srt", subtitle.encode())
        self.upload(name + ".en.srt", subtitle.replace("再看一次", "Look again").encode())
        added = self.api("/api/scan", {})["added"]
        self.assertEqual(len(added), 1)
        self.assertEqual(self.api("/api/scan", {})["added"], [])
        job = self.api("/job/" + added[0])
        self.assertEqual(job["source"]["sub"], subtitle)
        self.assertIn("Look again", job["source"]["subEN"])
        self.assertNotIn("reviews", job)
        asset = "/asset/" + added[0]
        self.request(asset, expected=403, headers={"Cookie": None})
        self.assertEqual(self.request(asset)[1], movie)
        for spec, a, b in [("2-4", 2, 4), ("-3", 7, 9), ("8-", 8, 9), ("8-30", 8, 9)]:
            headers, clip = self.request(asset, expected=206, headers={"Range": "bytes=" + spec})
            self.assertEqual(clip, movie[a:b+1])
            self.assertEqual(headers["Content-Range"], f"bytes {a}-{b}/10")
            self.assertEqual(headers["Content-Type"], "video/mp4")
            self.assertEqual(headers["Accept-Ranges"], "bytes")
        for spec in ["12-", "8-1", "-", "0-1,3-4"]:
            self.request(asset, expected=416, headers={"Range": "bytes=" + spec})
        headers, payload = self.request("/bundle/" + added[0])
        self.assertEqual(headers["Content-Type"], "application/zip")
        with ZipFile(io.BytesIO(payload)) as bundle:
            self.assertFalse(any(n.endswith(".mp4") for n in bundle.namelist()))
            self.assertEqual(bundle.read("sub.srt").decode("utf-8-sig"), subtitle)
            self.assertIn("Look again", bundle.read("subEN.srt").decode("utf-8-sig"))
            raw = json.loads(bundle.read("n8n-source.json"))
            self.assertEqual(raw["type"], "video")
            self.assertIn("守住", raw["content"])
            self.assertFalse(raw["publish_allowed"])
            self.assertEqual({x["platform"] for x in raw["targets"]}, {"bilibili_video", "youtube_video"})
            self.assertTrue(all(x["auto"] is False for x in raw["targets"]))
        self.assertEqual(self.api("/api/state")["history"], [])
        (self.store.inbox / (name + ".mp4")).write_bytes(b"replaced")
        self.request(asset, expected=400)

    def test_old_backup_preserves_manual_edits_without_publication(self):
        doc = {"id":"W1", "version":"v1", "title":"在未来找一条线索", "zh":"守望", "en":"Watchkeeper",
               "fact":"回到现在改变结果", "factEN":"Go back to change the result.",
               "edit":{"bilibili_video":"我的手改稿", "youtube_video":"My own version."}}
        old = {"schema":"amiya-desk-1", "state":{"docs":[doc], "index":0, "ch":"bilibili_video"},
               "posts":[]}
        added = self.api("/api/import", old)["added"]
        self.assertEqual(len(added), 1)
        self.assertEqual(self.api("/api/import", old)["added"], [])
        job = self.api("/job/" + added[0])
        self.assertEqual(job["source"]["id"], "W1")
        self.assertEqual(job["drafts"]["bilibili_video"]["text"], "我的手改稿")
        self.assertEqual(job["drafts"]["youtube_video"]["text"], "My own version.")
        self.assertEqual(job["drafts"]["youtube_video"]["options"]["privacy"], "private")
        with ZipFile(io.BytesIO(self.request("/bundle/" + added[0])[1])) as bundle:
            self.assertIn("我的手改稿", bundle.read("drafts/bilibili_video.txt").decode())
            bridge = json.loads(bundle.read("n8n-source.json"))
            self.assertNotIn("我的手改稿", bridge["content"])
            self.assertFalse(bridge["publish_allowed"])
        self.assertEqual(self.api("/api/state")["history"], [])


if __name__ == "__main__":
    unittest.main()
