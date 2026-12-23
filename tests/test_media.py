"""Run with python -m unittest discover -s tests -p test_media.py."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from studio import media


class TestSubtitles(unittest.TestCase):
    def test_reorder_repeat_and_clip(self):
        text = ("\ufeff1\r\n00:00:00,400 --> 00:00:01,000\r\n先停下\r\nStop\r\n\r\n"
                "2\r\n00:00:01,100 --> 00:00:02,900\r\n来吧")
        srt = media.retime_srt(text, [[2, 3], [.5, 1.2], [2, 3]])
        self.assertEqual(srt, "1\n00:00:00,000 --> 00:00:00,900\n来吧\n\n"
                              "2\n00:00:01,000 --> 00:00:01,500\n先停下\nStop\n\n"
                              "3\n00:00:01,600 --> 00:00:01,700\n来吧\n\n"
                              "4\n00:00:01,700 --> 00:00:02,600\n来吧\n")
        self.assertEqual(media.retime_srt(text, [[3, 4]]), "")

    def test_errors(self):
        for invalid in ["", "1\n00:00:01,000 -> 00:00:02,000\nhi",
                        "1\n00:00:01,000 --> 00:00:00,500\nhi"]:
            with self.assertRaises(ValueError):
                media.retime_srt(invalid, [[0, 1]])
        for invalid in [None, [], [[1, 1]], [[-1, .4]], [[False, 2]], [[0, float("inf")]],
                        [[0, float("nan")]], [["0", 1]], [[0, 1]] * 25, [[0, 1801]]]:
            with self.assertRaises(ValueError):
                media.retime_srt("00:00:00,000 --> 00:00:01,000\nhi", invalid)
        with patch.object(media.shutil, "which", return_value=None):
            self.assertFalse(media.available())


@unittest.skipUnless(media.available(), "FFmpeg + ffprobe are optional")
class TestIngest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "剪映 & 实机's 素材"
        self.path.mkdir()
        self.out = self.path / "粗剪"
        self.source = self.path / "操作 before #1.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "color=c=red:s=192x108:d=1:r=25[r];color=c=blue:s=192x108:d=2:r=25[b];"
                        "[r][b]concat=n=2:v=1:a=0", "-f", "lavfi", "-i",
                        "sine=frequency=440:duration=3,volume=enable='between(t,0.55,2.4)':volume=0",
                        "-threads", "1", "-c:v", "libx264", "-c:a", "aac", str(self.source)],
                       check=True)

    @staticmethod
    def _color(path, pos):
        return tuple(subprocess.check_output(["ffmpeg", "-v", "error", "-ss", str(pos),
                                              "-i", str(path), "-vf", "scale=1:1", "-frames:v", "1",
                                              "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]))

    def test_full_round_trip(self):
        original = hashlib.sha256(self.source.read_bytes()).digest()
        data = media.inspect_video(self.source, self.out)
        self.assertEqual((data["width"], data["height"]), (192, 108))
        self.assertAlmostEqual(data["duration"], 3, delta=.04)
        self.assertTrue(data["has_audio"])
        self.assertTrue(data["silences"])
        self.assertAlmostEqual(data["silences"][0][0], .55, delta=.09)
        self.assertAlmostEqual(data["silences"][0][1], 2.4, delta=.09)
        self.assertEqual(3, len(data["frames"]))
        for frame in data["frames"]:
            self.assertTrue((self.out / frame["file"]).read_bytes().startswith(b"\xff\xd8"))
        cut = media.render_roughcut(self.source, self.out, [[1.3, 2.1], [.1, .9], [1.3, 2.1]])
        movie = self.out / cut["file"]
        self.assertTrue(cut["has_audio"])
        self.assertAlmostEqual(cut["duration"], 2.4, delta=.06)
        self.assertGreater(self._color(movie, .35)[2], 200)
        self.assertGreater(self._color(movie, 1.25)[0], 200)
        self.assertGreater(self._color(movie, 2)[2], 200)
        info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-of", "json",
                                                   "-show_streams", str(movie)]))["streams"]
        self.assertEqual([s["codec_name"] for s in info], ["h264", "aac"])
        self.assertEqual(info[0]["pix_fmt"], "yuv420p")
        self.assertAlmostEqual(float(info[1]["duration"]), 2.4, delta=.05)
        with (self.out / cut["timeline"]).open(encoding="utf-8-sig") as f:
            timeline = list(csv.reader(f))
        self.assertEqual(timeline[-1], ["3", "1.3", "2.1", "1.6", "2.4"])
        self.assertEqual(original, hashlib.sha256(self.source.read_bytes()).digest())

    def test_no_audio(self):
        path = self.path / "无声.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.source), "-an", "-c:v", "copy",
                        str(path)], check=True)
        data = media.inspect_video(path, self.out)
        self.assertFalse(data["has_audio"])
        self.assertEqual(data["silences"], [])
        result = media.render_roughcut(path, self.out, [[0, 1]])
        self.assertFalse(result["has_audio"])
        self.assertAlmostEqual(result["duration"], 1, delta=.05)

    def test_invalid_rejected(self):
        with self.assertRaises(ValueError):
            media.render_roughcut(self.source, self.out, [[0, 5]])
        playlist = self.path / "fake.mp4"
        playlist.write_text("ffconcat version 1.0\nfile '操作 before #1.mp4'\n", encoding="utf8")
        with self.assertRaises((RuntimeError, ValueError)):
            media.inspect_video(playlist, self.out)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
