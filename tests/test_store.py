"""Integration tests for the review boundary. No network or real credentials."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from studio import store


YT = "youtube_video"
POST = "x"
URL = "https://x.com/i/web/status/123456"


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        env = patch.dict(os.environ, {
            "SAYORI_LIVE": "1",
            "SAYORI_X_USER_TOKEN": "fake-post-token",
            "SAYORI_X_LABEL": "test writer",
            "SAYORI_YOUTUBE_VIDEO_LABEL": "test channel",
            "SAYORI_YOUTUBE_ACCESS_TOKEN": "fake-video-token",
        }, clear=True)
        env.start()
        self.addCleanup(env.stop)
        send = patch.object(store.channels, "send", autospec=True,
                            return_value={"id": "123456", "url": URL})
        self.send = send.start()
        self.addCleanup(send.stop)
        offline = patch("socket.socket.connect", side_effect=AssertionError("network disabled"))
        offline.start()
        self.addCleanup(offline.stop)
        self.desk = store.Desk(Path(temporary.name))
        self.source = {"title": "试玩", "factEN": "The bridge moves at dawn."}
        self.job = self.desk.add(self.source, targets=[POST])

    def review(self, job, platform=POST):
        preview = self.desk.preview(job, platform)
        return {"confirm": True, "nonce": preview["nonce"], "code": preview["code"]}

    def current(self):
        return self.desk.get(self.job["id"])

    def assert_locked(self, job, platform=POST):
        # The store can safely reject a duplicate at either boundary.
        with self.assertRaises(ValueError):
            approval = self.review(job, platform)
            self.desk.release(job, platform, approval)

    def video_job(self):
        film = self.desk.inbox / "test.mp4"
        film.write_bytes(b"example")
        (film.with_suffix(".txt")).write_text("试玩片段", encoding="utf-8")
        job = self.desk.get(self.desk.scan(force=True)[0])
        edit = {"title": "Bridge", "text": "At dawn", "options": {
            "privacy": "private", "made_for_kids": False, "synthetic_media": False,
        }}
        self.desk.save(job, {"source": job["source"], "drafts": {YT: edit}})
        return self.desk.get(job["id"]), film

    def test_requires_opt_in_at_preview_and_send(self):
        del os.environ["SAYORI_LIVE"]
        with self.assertRaises(ValueError):
            self.review(self.job)
        os.environ["SAYORI_LIVE"] = "1"
        approval = self.review(self.job)
        os.environ["SAYORI_LIVE"] = "0"
        with self.assertRaises(ValueError):
            self.desk.release(self.current(), POST, approval)
        self.send.assert_not_called()

    def test_all_confirmation_fields_required(self):
        approval = self.review(self.job)
        for change in ({"code": "invalid"}, {"nonce": "invalid"},
                       {"confirm": False}, {"confirm": 1}, {"confirm": "true"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.desk.release(self.current(), POST, {**approval, **change})
        self.send.assert_not_called()

    def test_expiry_boundary(self):
        with patch.object(store, "now", return_value=100):
            approval = self.review(self.job)
        with patch.object(store, "now", return_value=100 + store.REVIEW_TTL):
            with self.assertRaises(ValueError):
                self.desk.release(self.current(), POST, approval)
        self.send.assert_not_called()

    def test_restart_invalidates_unconsumed_review(self):
        approval = self.review(self.job)
        reopened = store.Desk(self.desk.home)
        with self.assertRaises(ValueError):
            reopened.release(self.current(), POST, approval)
        self.send.assert_not_called()

    def test_different_credentials_or_label(self):
        approval = self.review(self.job)
        for name in ("SAYORI_X_LABEL", "SAYORI_X_USER_TOKEN"):
            with self.subTest(name=name), patch.dict(os.environ, {name: "changed"}):
                with self.assertRaises(ValueError):
                    self.desk.release(self.current(), POST, approval)
        self.send.assert_not_called()

    def test_edited_draft_requires_new_review(self):
        approval = self.review(self.job)
        stale = self.current()
        self.desk.save(self.current(), {"source": self.source, "drafts": {
            POST: {"title": "", "text": "The bridge moves at dusk."}}})
        for job in (stale, self.current()):
            with self.assertRaises(ValueError):
                self.desk.release(job, POST, approval)
        self.send.assert_not_called()

    def test_video_replacement_same_size_and_timestamp(self):
        job, film = self.video_job()
        approval = self.review(job, YT)
        stat = film.stat()
        film.write_bytes(b"EXAMPLE")
        os.utime(film, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        self.assertEqual(self.desk.path(job), film)
        with self.assertRaises(ValueError):
            self.desk.release(job, YT, approval)
        self.send.assert_not_called()

    def test_sends_only_reviewed_video_copy(self):
        job, film = self.video_job()
        approval = self.review(job, YT)
        copied = []

        def inspect(platform, title, text, video, options):
            copied.append((platform, title, text, video, video.read_bytes(), options))
            return {"id": "demo", "privacy": "private"}

        self.send.side_effect = inspect
        result = self.desk.release(job, YT, approval)
        self.assertEqual(result["status"], "sent")
        self.assertEqual(copied[0][:3], (YT, "Bridge", "At dawn"))
        self.assertNotEqual(copied[0][3], film)
        self.assertFalse(copied[0][3].exists())
        self.assertEqual(copied[0][4:], (film.read_bytes(), job["drafts"][YT]["options"]))
        self.assert_locked(self.desk.get(job["id"]), YT)
        self.send.assert_called_once()

    def test_success_cannot_be_replayed_or_duplicated_from_another_job(self):
        approval = self.review(self.job)
        stale = self.current()
        result = self.desk.release(self.current(), POST, approval)
        self.assertEqual(result["status"], "sent")
        self.send.assert_called_once_with(POST, "", self.job["drafts"][POST]["text"], None, {})
        with self.assertRaises(ValueError):
            self.desk.release(stale, POST, approval)
        self.assert_locked(self.desk.add(self.source, targets=[POST]))
        self.send.assert_called_once()
        self.assertEqual(len(self.desk.history()), 1)

    def test_timeout_remains_locked_after_restart(self):
        self.send.side_effect = TimeoutError("not for display")
        approval = self.review(self.job)
        result = self.desk.release(self.current(), POST, approval)
        self.assertEqual(result["status"], "uncertain")
        self.desk = store.Desk(self.desk.home)
        self.assertNotIn("not for display", str(self.desk.history()))
        self.assert_locked(self.current())
        self.send.assert_called_once()

    def test_manual_receipt_blocks_live_submission(self):
        self.desk.confirm_manual(self.job, POST, URL)
        self.assert_locked(self.current())
        self.send.assert_not_called()

    def test_manual_receipt_revokes_existing_review(self):
        approval = self.review(self.job)
        self.desk.confirm_manual(self.current(), POST, URL)
        with self.assertRaises(ValueError):
            self.desk.release(self.current(), POST, approval)
        self.send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
