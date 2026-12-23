"""Opt-in, foreground, local-only whisper.cpp transcription."""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import wave

from .media import _FORMATS, _ms


def _local(value):
    # Reject URLs and UNC paths before trying to stat them.
    raw = str(value)
    if not raw or raw.startswith(("//", "\\\\")) or re.match(r"^[a-zA-Z][\w+.-]+:", raw):
        raise ValueError("请使用本机文件路径，不能使用网址或网络共享")
    path = Path(raw).expanduser().resolve()
    if str(path).startswith(("//", "\\\\")) or not path.is_file():
        raise ValueError("本机文件不存在或不是普通文件")
    return path


def _program(name):
    if "/" in name or "\\" in name or ":" in name:
        path = _local(name)
    else:
        path = _local(shutil.which(name) or "")
    if not os.access(path, os.X_OK) or path.suffix.lower() in (".cmd", ".bat"):
        raise ValueError("请选择可执行程序")
    return path


def _config():
    try:
        model = _local(os.environ.get("SAYORI_WHISPER_MODEL", "").strip())
        if model.stat().st_size == 0:
            raise ValueError("模型文件为空")
        return (_program("ffmpeg"), _program(os.environ.get("SAYORI_WHISPER_CLI", "").strip()
                                              or "whisper-cli"), model)
    except (ValueError, OSError, RuntimeError) as exc:
        raise RuntimeError("请安装 FFmpeg、whisper-cli，设置 SAYORI_WHISPER_MODEL 和可选的 SAYORI_WHISPER_CLI") from exc


def available() -> bool:
    """Check paths only. Never run the model on startup."""
    try:
        _config()
        return True
    except RuntimeError:
        return False


def _run(args, directory, timeout, label):
    # Do not pass the publisher's API keys or other account configuration to children.
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "PATH", "SYSTEMROOT", "WINDIR", "TMP", "TEMP", "TMPDIR", "HOME", "USERPROFILE",
        "LANG", "LC_ALL", "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "CUDA_VISIBLE_DEVICES",
    }}
    try:
        subprocess.run([str(a) for a in args], cwd=directory, env=env, check=True,
                       timeout=timeout, shell=False, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"{label}超时，已停止，请尝试更短的片段") from exc
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RuntimeError(f"{label}失败，请检查首条音轨、本地程序、模型与语言") from exc


def _read_srt(path):
    if path.is_symlink() or not path.is_file() or not path.stat().st_size:
        raise RuntimeError("没有得到字幕，请检查是否有人声、音轨及模型语言")
    if path.stat().st_size > 1_000_000:
        raise RuntimeError("字幕过大，请分段转写")
    try:
        text = path.read_text(encoding="utf-8-sig").strip()
        for block in re.split(r"\n[ \t]*\n+", text):
            lines = block.strip().splitlines()
            if len(lines) < 3 or not lines[0].isdigit():
                raise ValueError
            start, end = map(_ms, lines[1].split("-->"))
            if end <= start or not any(x.strip() for x in lines[2:]):
                raise ValueError
    except ValueError as exc:
        raise RuntimeError("本地转写结果不是有效的 UTF-8 SRT，请检查 whisper-cli 版本") from exc
    return text + "\n"


def transcribe(source: Path, language="zh") -> str:
    """Transcribe the first audio stream. No download, sidecar or external API."""
    if not isinstance(language, str) or not re.fullmatch(r"auto|[a-z]{2,3}", language):
        raise ValueError("语言请用 zh、en、ja 等小写语言代码或 auto")
    ffmpeg, whisper, model = _config()
    source = _local(source)
    with tempfile.TemporaryDirectory(prefix="sayori-speech-") as temp:
        folder = Path(temp)
        wav = folder / "audio.wav"
        srt = folder / "captions.srt"
        # FFmpeg cannot process playlist/network inputs and refuses to overwrite.
        _run([ffmpeg, "-nostdin", "-v", "error", "-n", "-protocol_whitelist", "file",
              "-format_whitelist", _FORMATS + ",wav,flac,mp3,aac,opus", "-i", source,
              "-map", "0:a:0", "-vn", "-sn", "-dn", "-map_metadata", "-1", "-t", 21601,
              "-ar", 16000, "-ac", 1, "-c:a", "pcm_s16le", "-f", "wav", wav],
             folder, 300, "提取音轨")
        try:
            with wave.open(str(wav), "rb") as stream:
                frames = stream.getnframes()
                if not 0 < frames <= 21600 * 16000:
                    raise ValueError("请选择非空且不超过 6 小时的素材")
        except (OSError, wave.Error, EOFError) as exc:
            raise RuntimeError("无法读取提取的音轨") from exc
        if srt.is_symlink() or srt.exists():
            raise RuntimeError("字幕文件已存在，拒绝覆盖")
        _run([whisper, "-m", model, "-l", language, "-f", wav, "-osrt", "-of", folder / "captions"],
             folder, 3600, "本地转写")
        return _read_srt(srt)
