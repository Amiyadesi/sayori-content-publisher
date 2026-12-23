"""Synthetic local WAV + mock CLI, no model or account needed."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
import wave

from studio import speech


SRT = "1\n00:00:00,000 --> 00:00:00,750\n听得见吗？\n"


class TestSpeech(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "剪映 & 默认 片段.wav"
        self._wav(self.source, 44100)
        self.model = self.root / "模型.bin"
        self.model.write_bytes(b"mock")
        config = mock.patch.dict(os.environ, {"SAYORI_WHISPER_CLI": sys.executable,
                                               "SAYORI_WHISPER_MODEL": str(self.model),
                                               "SAYORI_KEY": "not-for-subprocess"})
        config.start()
        self.addCleanup(config.stop)
        self.calls = []

    @staticmethod
    def _wav(path, rate):
        with wave.open(str(path), "wb") as h:
            h.setparams((1, 2, rate, 0, "NONE", ""))
            h.writeframes(b"\0\0" * rate)

    def _cli(self, cmd, **kwargs):
        self.calls.append(cmd)
        self.assertIn("-osrt", cmd)
        self.assertEqual(cmd[cmd.index("-m")+1], str(self.model.resolve()))
        self.assertEqual(cmd[cmd.index("-l")+1], "zh")
        self.assertFalse(kwargs["shell"])
        self.assertNotIn("SAYORI_KEY", kwargs["env"])
        with wave.open(cmd[cmd.index("-f")+1], "rb") as wav:
            self.assertEqual((wav.getframerate(), wav.getsampwidth(), wav.getnchannels()), (16000, 2, 1))
        path = Path(cmd[cmd.index("-of")+1] + ".srt")
        self.assertFalse(path.exists())
        path.write_text("\ufeff"+SRT, encoding="utf-8")

    @mock.patch.object(speech.shutil, "which", return_value=sys.executable)
    def test_success(self, _which):
        existing = self.source.with_suffix(".srt")
        existing.write_text("不要覆盖", encoding="utf-8")
        previous = self.source.read_bytes()

        def fake(cmd, **kwargs):
            if "-osrt" in cmd:
                return self._cli(cmd, **kwargs)
            self.calls.append(cmd)
            self.assertEqual(cmd[cmd.index("-protocol_whitelist")+1], "file")
            self.assertIn("-n", cmd)
            self._wav(cmd[-1], 16000)
        with mock.patch.object(speech.subprocess, "run", side_effect=fake) as proc:
            self.assertTrue(speech.available())
            proc.assert_not_called()
            self.assertEqual(speech.transcribe(self.source), SRT)
            self.assertFalse(Path(self.calls[0][-1]).parent.exists())
        self.assertEqual(self.source.read_bytes(), previous)
        self.assertEqual(existing.read_text(encoding="utf-8"), "不要覆盖")

    @mock.patch.object(speech.shutil, "which", return_value=sys.executable)
    def test_reject_url_missing_model_and_invalid_lang(self, _which):
        with mock.patch.object(speech.subprocess, "run") as proc:
            for path in ("https://example.invalid/test", "//remote/share", r"\\host\share", self.root):
                with self.assertRaises(ValueError):
                    speech.transcribe(path)
            with self.assertRaises(ValueError):
                speech.transcribe(self.source, "--help")
            with mock.patch.dict(os.environ, {"SAYORI_WHISPER_MODEL": "https://example.invalid/model"}):
                self.assertFalse(speech.available())
                with self.assertRaises(RuntimeError):
                    speech.transcribe(self.source)
            proc.assert_not_called()

    @mock.patch.object(speech.shutil, "which", return_value=sys.executable)
    def test_failures_leave_no_temp(self, _which):
        for reason in ("timeout", "no speech", "bad srt", "collision"):
            dirs = []
            def fake(cmd, **kwargs):
                folder = kwargs["cwd"]
                dirs.append(folder)
                if "-osrt" not in cmd:
                    self._wav(cmd[-1], 16000)
                    if reason == "collision":
                        (folder/"captions.srt").write_bytes(b"existing")
                elif reason == "timeout":
                    raise subprocess.TimeoutExpired(cmd, 3600)
                elif reason == "bad srt":
                    (folder/"captions.srt").write_bytes(b"not an SRT")
            with mock.patch.object(speech.subprocess, "run", side_effect=fake):
                with self.assertRaises(RuntimeError):
                    speech.transcribe(self.source)
            self.assertFalse(dirs[0].exists())
            self.assertEqual(len(dirs), 1 if reason == "collision" else 2)

    @mock.patch.object(speech, "_config")
    def test_real_ffmpeg_mock_model(self, config):
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            self.skipTest("FFmpeg not installed")
        config.return_value = (ffmpeg, sys.executable, self.model)
        real = subprocess.run
        def invoke(cmd, **kwargs):
            return (self._cli if "-osrt" in cmd else real)(cmd, **kwargs)
        with mock.patch.object(speech.subprocess, "run", side_effect=invoke):
            self.assertEqual(speech.transcribe(self.source), SRT)
