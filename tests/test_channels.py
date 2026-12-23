"""No public network calls. OAuth tests use only a simulated loopback browser."""
import base64
import contextlib
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import stat
import tempfile
from threading import Thread
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlencode, urlsplit

from studio import channels as ch
import youtube_setup as setup


class Replies:
    def __init__(self, code=200, data=None, headers=None):
        self.status = code
        self.data = data if data is not None else {}
        self.headers = headers or {}

    def read(self, limit):
        return json.dumps(self.data).encode()[:limit]

    def getheader(self, name, default):
        return self.headers.get(name, default)


class FakeNet:
    """Return one isolated connection per operation, fail on unexpected network."""
    def __init__(self):
        self.responses = []
        self.calls = []

    def connect(self, host, timeout):
        if not self.responses:
            raise AssertionError("Unexpected network attempt")
        connection = mock.Mock()
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            connection.getresponse.side_effect = response
        else:
            connection.getresponse.return_value = response

        def capture(method, path, body, headers):
            self.calls.append((host, method, path, body, headers))
        connection.request.side_effect = capture
        return connection


class ChannelTest(unittest.TestCase):
    def setUp(self):
        self.net = FakeNet()
        patches = [mock.patch.dict(os.environ, {}, clear=True),
                   mock.patch.object(ch.http.client, "HTTPSConnection", self.net.connect)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.video = self.root / "剪映 片段.mp4"
        self.video.write_bytes(b"12345678")

    def test_unconfigured_is_local(self):
        self.assertEqual(ch.available(), dict.fromkeys(["youtube_video", "bluesky", "discord", "x"], False))
        for p in (*ch.available(), "not_an_adapter"):
            with self.subTest(p=p), self.assertRaises(ch.ChannelError):
                ch.send(p, "title", "text", self.video, {"privacy": "private"})
        self.assertEqual([], self.net.calls)

    def test_discord_exact_text_no_mentions(self):
        os.environ["SAYORI_DISCORD_WEBHOOK"] = "https://discord.com/api/webhooks/456/key"
        os.environ["SAYORI_DISCORD_GUILD_ID"] = "111"
        self.net.responses = [Replies(200, {"id": "222", "channel_id": "333", "token": "secret"})]
        text = "@everyone  test <@444>\n🎮"
        result = ch.send("discord", "unused", text, self.video, {})
        self.assertEqual({"id": "222", "url": "https://discord.com/channels/111/333/222"}, result)
        host, method, path, body, headers = self.net.calls[0]
        self.assertEqual((host, method, path), ("discord.com", "POST", "/api/v10/webhooks/456/key?wait=true"))
        self.assertEqual(json.loads(body), {"content": text, "allowed_mentions": {"parse": []}})
        self.assertNotIn("Authorization", headers)

    def test_bad_hooks_and_long_message(self):
        for url in ("http://discord.com/api/webhooks/1/a", "https://discord.com.attacker.test/api/webhooks/1/a",
                    "https://discord.com/api/webhooks/1/a?wait=false", "https://invalid.test/discord.com",
                    "https://discord.com/api/webhooks/a/b", "https://discord.com@invalid.test/api/webhooks/1/t"):
            os.environ["SAYORI_DISCORD_WEBHOOK"] = url
            self.assertFalse(ch.available()["discord"])
        with self.assertRaises(ch.ChannelError):
            ch.validate("discord", "", "a" * 2001, None)
        self.assertEqual([], self.net.calls)

    def test_facets_utf8(self):
        urls = ["https://example.org/a_(b)", "https://example.org/x/中文?q=1&test=2"]
        text = f"🎮 看这里（{urls[0]}）。\nAgain: {urls[1]}!"
        os.environ.update(SAYORI_BLUESKY_HANDLE="@ami.example", SAYORI_BLUESKY_APP_PASSWORD="mock-key")
        uri = "at://did:plc:abc/app.bsky.feed.post/sample"
        self.net.responses = [Replies(data={"did": "did:plc:abc", "accessJwt": "stub"}),
                              Replies(data={"uri": uri})]
        result = ch.send("bluesky", "unused", text, None, {})
        self.assertEqual(result["url"], "https://bsky.app/profile/did:plc:abc/post/sample")
        self.assertEqual(result["id"], uri)
        self.assertEqual(json.loads(self.net.calls[0][3])["identifier"], "ami.example")
        self.assertEqual(self.net.calls[1][4]["Authorization"], "Bearer stub")
        record = json.loads(self.net.calls[1][3])["record"]
        self.assertEqual(text, record["text"])
        self.assertEqual(2, len(record["facets"]))
        for url, facet in zip(urls, record["facets"]):
            idx = facet["index"]
            self.assertEqual(url.encode(), text.encode()[idx["byteStart"]:idx["byteEnd"]])
            self.assertEqual(url, facet["features"][0]["uri"])

    def test_length_and_unsupported(self):
        for platform, text in [("x", "中" * 141), ("bluesky", "👽" * 301), ("discord", "  "),
                                ("bilibili_video", "unavailable")]:
            with self.subTest(platform=platform), self.assertRaises(ch.ChannelError):
                ch.validate(platform, "", text, None)
        self.assertEqual(ch._x_weight("中 🎮 https://example.org/page."), 30)
        self.assertEqual([], self.net.calls)

    def test_x_posts_once(self):
        os.environ["SAYORI_X_USER_TOKEN"] = "fake"
        self.net.responses = [Replies(201, {"data": {"id": "444"}})]
        response = ch.send("x", "", "文字", None)
        self.assertEqual(response["url"], "https://x.com/i/web/status/444")
        self.assertEqual(self.net.calls[0][:3], ("api.x.com", "POST", "/2/tweets"))
        self.assertEqual(json.loads(self.net.calls[0][3]), {"text": "文字"})
        self.assertEqual(1, len(self.net.calls))

    def test_fail_closed_no_redirect_retry_or_leak(self):
        os.environ["SAYORI_X_USER_TOKEN"] = "private123"
        for reply in [Replies(307, headers={"Location": "https://example.org/private123"}),
                      Replies(401, {"details": "private123"}), Replies(503), OSError("private123"),
                      Replies(200, {"data": {"id": "private123"}})]:
            self.net.responses = [reply]
            self.net.calls.clear()
            with self.assertRaises(ch.ChannelError) as exc:
                ch.send("x", "", "text", None)
            self.assertNotIn("private123", str(exc.exception))
            self.assertEqual(1, len(self.net.calls))

    def test_youtube_metadata_and_chunks(self):
        os.environ["SAYORI_YOUTUBE_ACCESS_TOKEN"] = "token"
        url = "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=mock"
        self.net.responses = [
            Replies(headers={"Location": url}), Replies(308, headers={"Range": "bytes=0-4"}),
            Replies(201, {"id": "test123", "status": {"privacyStatus": "private"}})]
        with mock.patch.object(ch, "_CHUNK", 5):
            result = ch.send("youtube_video", "声", "🎮", self.video,
                             {"privacy": "unlisted", "made_for_kids": False, "synthetic_media": True})
        self.assertEqual("private", result["privacy"])
        self.assertEqual("https://www.youtube.com/watch?v=test123", result["url"])
        init, first, last = self.net.calls
        self.assertIn("notifySubscribers=false", init[2])
        self.assertEqual(json.loads(init[3]), {
            "snippet": {"title": "声", "description": "🎮"},
            "status": {"privacyStatus": "unlisted", "selfDeclaredMadeForKids": False,
                       "containsSyntheticMedia": True}})
        self.assertEqual(init[4]["X-Upload-Content-Length"], "8")
        for part in (first, last):
            self.assertEqual(part[1], "PUT")
            self.assertEqual(part[4]["Authorization"], "Bearer token")
            self.assertEqual(part[4]["Content-Type"], "video/mp4")
        self.assertEqual(first[4]["Content-Range"], "bytes 0-4/8")
        self.assertEqual(last[4]["Content-Range"], "bytes 5-7/8")
        self.assertEqual(first[3] + last[3], b"12345678")

    def test_refresh_exchange_and_stop_on_wrong_range(self):
        os.environ.update(SAYORI_YOUTUBE_CLIENT_SECRET="fake", SAYORI_YOUTUBE_CLIENT_ID="cid",
                          SAYORI_YOUTUBE_REFRESH_TOKEN="abc+123")
        self.net.responses = [Replies(data={"access_token": "tok"}),
                              Replies(headers={"Location": "https://youtube.googleapis.com/upload/youtube/v3/videos?upload_id=d"}),
                              Replies(308, headers={"Range": "bytes=0-2"})]
        with self.assertRaises(ch.ChannelError):
            ch.send("youtube_video", "ok", "", self.video, {"privacy": "private"})
        exchange, init, upload = self.net.calls
        self.assertEqual("oauth2.googleapis.com", exchange[0])
        self.assertEqual(["abc+123"], parse_qs(exchange[3].decode())["refresh_token"])
        self.assertEqual(init[4]["Authorization"], "Bearer tok")
        self.assertEqual(upload[0], "youtube.googleapis.com")

    def test_bad_upload_location_rejected(self):
        os.environ["SAYORI_YOUTUBE_ACCESS_TOKEN"] = "mock"
        for host in ["http://www.googleapis.com", "https://www.googleapis.com@bogus.invalid",
                     "https://www.googleapis.com.bogus.invalid", "https://www.googleapis.com/fake"]:
            self.net.responses = [Replies(headers={"Location": host + ch._VIDEO_PATH + "?id=foo"})]
            with self.assertRaises(ch.ChannelError):
                ch.send("youtube_video", "ok", "", self.video, {"privacy": "private"})
        self.assertEqual(4, len(self.net.calls))

    def test_explicit_youtube_visibility_and_file_required(self):
        for title, video, options in [
            ("ok", None, {"privacy": "public"}), ("ok", self.video, {}),
            ("ok", self.video, {"privacy": "link"}), ("ok", self.video, {"privacy": "private", "made_for_kids": 1}),
            ("<bad>", self.video, {"privacy": "public"}), ("t" * 101, self.video, {"privacy": "private"}),
            ("ok", self.root / "missing.mp4", {"privacy": "public"})]:
            with self.assertRaises(ch.ChannelError):
                ch.validate("youtube_video", title, "", video, options)
        self.assertEqual([], self.net.calls)

    def client_fixture(self):
        client = self.root / "client.json"
        client.write_text(json.dumps({"installed": {
            "client_id": "demo.apps.googleusercontent.com", "client_secret": "fake-secret",
            "auth_uri": "https://bad.example", "token_uri": "https://bad.example",
        }}), encoding="utf-8")
        return client

    def test_local_pkce_callback_and_storage(self):
        client = self.client_fixture()
        dest = self.root / "data" / "youtube.env"
        self.net.responses = [Replies(data={"scope": setup.SCOPE, "refresh_token": "mock-refresh"})]
        captures = {}
        threads = []

        def fake_browser(uri):
            target = urlsplit(uri)
            args = parse_qs(target.query)
            self.assertEqual("accounts.google.com", target.netloc)
            self.assertEqual([setup.SCOPE], args["scope"])
            self.assertEqual(["S256"], args["code_challenge_method"])
            self.assertNotIn("fake-secret", uri)
            redirect = urlsplit(args["redirect_uri"][0])
            self.assertEqual(redirect.hostname, "127.0.0.1")
            captures.update(args)
            def browser():
                for state in ("untrusted", args["state"][0]):
                    cli = http.client.HTTPConnection(redirect.netloc, timeout=3)
                    query = urlencode({"code": "code-not-logged", "state": state})
                    cli.request("GET", "/?" + query)
                    res = cli.getresponse()
                    captures.setdefault("responses", []).append(res.status)
                    res.read()
                    cli.close()
            t = Thread(target=browser, daemon=True)
            threads.append(t)
            t.start()
            return True

        out = io.StringIO()
        with mock.patch.object(setup.webbrowser, "open", fake_browser), contextlib.redirect_stderr(out):
            setup.authorize(client, dest)
        threads[0].join(5)
        self.assertEqual(captures["responses"], [400, 200])
        self.assertNotIn("code-not-logged", out.getvalue())
        self.assertEqual(len(self.net.calls), 1)
        token = self.net.calls[0]
        self.assertEqual(token[:3], ("oauth2.googleapis.com", "POST", "/token"))
        args = parse_qs(token[3].decode())
        self.assertEqual(captures["redirect_uri"], args["redirect_uri"])
        expected = hashlib.sha256(args["code_verifier"][0].encode()).digest()
        self.assertEqual(captures["code_challenge"][0], base64.urlsafe_b64encode(expected).decode().rstrip("="))
        self.assertEqual(dest.read_text().splitlines(), [
            "SAYORI_YOUTUBE_CLIENT_ID=demo.apps.googleusercontent.com",
            "SAYORI_YOUTUBE_CLIENT_SECRET=fake-secret",
            "SAYORI_YOUTUBE_REFRESH_TOKEN=mock-refresh"])
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(dest.stat().st_mode), 0o600)

    def test_oauth_failure_never_replaces_credentials(self):
        client = self.client_fixture()
        dest = self.root / "youtube.env"
        dest.write_text("SENTINEL")
        with mock.patch.object(setup, "_wait_for_code", return_value=("mock", "http://127.0.0.1:1234/")) as wait:
            with self.assertRaises(setup.SetupError):
                setup.authorize(client, dest)
            wait.assert_not_called()
            for data in ({"refresh_token": "token\nEVIL=1"}, {}, {"scope": "unrelated", "refresh_token": "temp"}):
                self.net.responses = [Replies(data=data)]
                with self.assertRaises(setup.SetupError):
                    setup.authorize(client, dest, replace=True)
                self.assertEqual(dest.read_text(), "SENTINEL")
            self.net.responses = [Replies(data={"refresh_token": "mock"})]
            setup.authorize(client, dest, replace=True)
            self.assertIn("SAYORI_YOUTUBE_REFRESH_TOKEN=mock", dest.read_text())


if __name__ == "__main__":
    unittest.main()
