"""Offline fixtures only; no accounts, browser or network required."""
import io
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from studio import collect as c


def encode(items):
    return json.dumps({"items": items}).encode()


class LocalStats(unittest.TestCase):
    def test_bilibili_csv(self):
        s = ("数据范围：当月\n稿件标题,BV号,播放量,评论数,投币数,收藏,点赞,发布时间\n"
             '"图,文",BV1gc1LzoEeo,"1,201",--,22,0,6,2026-09-20\n'
             "时间解谜,BV1bZ1yz3EBC,1.21万,0,,1,2,2026年11月29日")
        a, b = c.parse_csv(s.encode("gb18030"))
        self.assertEqual((a["platform"], a["views"], a["comments"], a["favorites"]),
                         ("bilibili_video", 1201, None, 0))
        self.assertEqual(a["url"], "https://www.bilibili.com/video/BV1gc1LzoEeo/")
        self.assertEqual((b["views"], b["comments"], b["coins"], b["date"]), (12100, 0, None, "2026-11-29"))

    def test_yt_csv(self):
        s = ('Content,Video title,Video publish time,Duration,Views,Subscribers,Subscribers gained\n'
             'Total,,,,500,12,17\n9tKfUfVxHS8,Intro,"Sep 3, 2026",10,20K,-1,2\n')
        a, = c.parse_csv(s.encode("utf-8-sig"))
        self.assertEqual((a["date"], a["views"], a["followers"]), ("2026-09-03", 20000, 2))
        self.assertEqual(a["url"], "https://www.youtube.com/watch?v=9tKfUfVxHS8")
        self.assertEqual(a["platform"], "youtube_video")
        self.assertEqual(len(c.recommend([a])), 1)

    def test_old_tracker(self):
        s = ("内容 ID,平台,形态,标题,帖子链接,发布日期,投入分钟,观察 D28,D2 播放或阅读,D2 有效反馈,"
             "D7 播放或阅读,D7 有效反馈,D7 新增关注,D7 外链点击,D7 可归因试玩,D7 Steam 已跟踪访问,D7 归因愿望单,"
             "D7 数据依据,D28 播放或阅读\n"
             "W1,YouTube 视频,横屏短片,Watchkeeper,https://youtu.be/9tKfUfVxHS8?si=short,2026-10-30,"
             "30,是,80,0,90,2,4,5,2,3,1,private note,\n")
        a, b = c.parse_csv(s.encode())
        self.assertNotIn("private note", str((a,b)))
        self.assertEqual((a["window"], a["views"], a["feedback"]), ("d2", 80, 0))
        self.assertEqual((b["window"], b["minutes"], b["tracked"], b["wishlists"], b["plays"]),
                         ("d7", 30, 3, 1, 2))
        self.assertEqual(b["url"], "https://www.youtube.com/watch?v=9tKfUfVxHS8")
        self.assertNotEqual(a["id"], b["id"])
        first, = c.recommend([a,b])
        self.assertEqual(first["source_id"], b["id"])
        self.assertIn("每小时 4.0", first["reason"])

    def test_old_baseline_multiple_metrics(self):
        raw = ("快照日,平台或项目,作品或仓库,原日期或期号,指标,数值,赞,币,藏,URL\n"
               "2026-12-12,B站,,,粉丝,22,,,,https://space.bilibili.com/3546919890585725\n"
               "2026-12-12,YouTube,Test,#2,累计播放,5,,,,https://youtu.be/9tKfUfVxHS8\n"
               "2026-12-11,YouTube,Test,#2,累计播放,1,,,,https://www.youtube.com/watch?v=9tKfUfVxHS8\n"
               "2026-12-12,GitHub,ThatGameJam,,Star,2,,,,https://github.com/Amiyadesi/ThatGameJam\n"
               "2026-12-12,GitHub,owned,,Star (fork),6,,,,https://github.com/Amiyadesi/owned\n")
        rows = c.parse_csv(raw.encode())
        self.assertEqual(len(rows),4)
        self.assertEqual(rows[0]["metric_value"],22)
        self.assertIsNone(rows[0]["followers"])
        self.assertEqual(rows[1]["views"],5)
        self.assertEqual(rows[2]["stars"],2)
        self.assertEqual(len(c.recommend(rows)),2)

    def test_csv_bounds_and_empty(self):
        for s in [b"",b"wrong,header\n1,2", b"title,views\na,1,2", b"Title,Views\n,",b"Title,Views\n\x00,2",
                  b"x" * (8 * 1024 * 1024 + 1)]:
            with self.assertRaises(ValueError):
                c.parse_csv(s)

    def test_csv_no_follow_and_no_secrets(self):
        raw = ("标题;链接;播放量\n公开;https://example.com/public?token=SECRET;0\n"
               "bad;https://user:SECRET@evil.test;na\nother;javascript:alert(1);34%\n"
               "秘密;https://blog.sayori.org/posts/sayori-diary-12-12/;30\n")
        with patch.object(c.http,"build_opener",side_effect=AssertionError("network")):
            rows = c.parse_csv(raw.encode("utf-16"))
        self.assertEqual(len(rows),3)
        self.assertNotIn("SECRET",str(rows))
        self.assertNotIn("javascript",str(rows))
        self.assertIsNone(rows[-1]["views"])

    def test_statistics_boundaries(self):
        s = ("平台\t标题\t窗口\t形态\t播放\nB站\t守望\td7\t横屏\t900\n"
             "B站\t溯\td7\t横屏\t50\nB站\t窗口\td7\t横屏\t60\n"
             "B站\tOther\td2\t横屏\t9000\nYT\ttest\td7\t横屏\t8000\n"
             "B站\t竖片\td7\t竖屏\t5000\n")
        rows = c.parse_csv(s.encode())
        recs = c.recommend(rows)
        self.assertIn("3 条中位数 60",recs[0]["reason"])
        self.assertEqual(recs[0]["platform"],"bilibili_video")
        self.assertIn("守望",recs[0]["title"])
        self.assertEqual(recs,c.recommend(rows+rows))


class NetFixtures(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_rss_and_partial_failure(self):
        rss = ('<rss><channel><item><title>公开</title><link>https://blog.sayori.org/posts/ok/</link>'
               '<pubDate>Fri, 29 Nov 2026 02:00:00 GMT</pubDate></item>'
               '<item><title>内链</title><link>http://127.0.0.1/posts/</link></item>'
               '<item><title>秘密</title><link>/posts/sayori-diary-a/</link></item></channel></rss>')
        with patch.object(c,"_read",side_effect=[rss.encode(), OSError("DO NOT LOG")]) as read:
            result=c.collect(["blog","youtube","github","blog","https://host.invalid"])
        self.assertEqual(read.call_count,2)
        self.assertEqual(len(result["errors"]),3)
        self.assertNotIn("DO NOT LOG",str(result))
        self.assertEqual(len(result["items"]),1)
        self.assertEqual(result["items"][0]["date"],"2026-11-29")
        self.assertIsNone(result["items"][0]["views"])

    def test_bad_rss(self):
        for xml in [b'<!DOCTYPE feed><rss/>', b'<html/>', b'<feed', b'\xff']:
            with patch.object(c, "_read", return_value=xml):
                self.assertTrue(c.collect(["blog"])["errors"])

    @patch.dict(os.environ,{"GITHUB_USER":"Amiyadesi"})
    def test_public_only(self):
        repos = [{"name":"case","private":False,"stargazers_count":0,"pushed_at":"2026-05-23T09:00:00Z"},
                 {"name":"secret","private":True},{"name":"fork","private":False,"fork":True},
                 {"name":"archive","private":False,"archived":True}]
        with patch.object(c,"_read",return_value=json.dumps(repos).encode()) as mock:
            result=c.collect(["github"])
        self.assertEqual(mock.call_args.args[:2],("api.github.com","/users/Amiyadesi/repos"))
        row, = result["items"]
        self.assertEqual(row["date"],"2026-05-23")
        self.assertEqual(row["stars"],0)

    @patch.dict(os.environ,{"YOUTUBE_API_KEY":"DUMMY","YOUTUBE_HANDLE":"@Amiya_desi"})
    def test_no_deriving_from_youtube_api(self):
        ids=["abc123XYZ_9","xyz789zxy_8"]
        responses=[encode([{"id":"channel","contentDetails":{"relatedPlaylists":{"uploads":"playlist"}}}]),
                   encode([{"contentDetails":{"videoId":i}} for i in ids]),
                   encode([{"id":ids[0],"status":{"privacyStatus":"public"},
                           "snippet":{"title":"Time","publishedAt":"2026-11-15T00:01:02Z","channelId":"channel"},
                           "statistics":{"viewCount":"0","likeCount":"4"}},
                           {"id":ids[1],"status":{"privacyStatus":"unlisted"}}])]
        with patch.object(c,"_read",side_effect=responses) as mock:
            result=c.collect(["youtube"])
        self.assertEqual(mock.call_count,3)
        self.assertNotIn("DUMMY",str(result))
        row, = result["items"]
        self.assertEqual((row["views"], row["comments"], row["likes"]),(0,None,4))
        self.assertEqual(c.recommend(result["items"]),[])

    @patch.dict(os.environ,{"YOUTUBE_API_KEY":"DUMMY"})
    def test_error_scrubbing(self):
        with patch.object(c,"_read",side_effect=HTTPError("DUMMY", 403, "DUMMY", {}, io.BytesIO(b"DUMMY"))):
            result=c.collect(["youtube"])
        self.assertIn("HTTP 403",str(result))
        self.assertNotIn("DUMMY",str(result))

    def test_cap_and_no_redirect(self):
        with self.assertRaises(c._Issue):
            c._read("arbitrary.invalid","/")
        with self.assertRaises(c._Issue):
            c._read("api.github.com","/",key="no")
        self.assertIsNone(c._NoFollow().redirect_request(None,None,302,"",{},"https://example.org/"))
        with patch.object(c.http,"build_opener") as mock:
            mock.return_value.open.return_value = io.BytesIO(b'x' * (8 * 1024 * 1024 + 1))
            with self.assertRaises(c._Issue):
                c._read("www.googleapis.com","/test",key="fixture")
            req = mock.return_value.open.call_args.args[0]
            self.assertNotIn("fixture",req.full_url)
            self.assertEqual(req.get_method(),"GET")
            self.assertEqual(dict(req.header_items())["X-goog-api-key"],"fixture")


if __name__ == "__main__":
    unittest.main()
