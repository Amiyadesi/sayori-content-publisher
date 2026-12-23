"""Offline ingest and rough cuts for a local NLE. No shell, network or source edits."""
from __future__ import annotations

import csv
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import time
from fractions import Fraction
from pathlib import Path

# Reject playlists, concat manifests, devices and nested network protocols as sources.
_FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,flv,mpegts,mpeg,ogg,asf"
_LOCAL = ["-protocol_whitelist", "file", "-format_whitelist", _FORMATS]
_FFMPEG = ["ffmpeg", "-hide_banner", "-nostdin", "-n"]
_CUE = re.compile(r"(\d{1,3}):([0-5]\d):([0-5]\d)[,.](\d{3})")
_MAX_PIECES = 24


def available() -> bool:
    return bool(shutil.which("ffprobe") and shutil.which("ffmpeg"))


def _run(cmd, timeout, *, verbose=False):
    exe = shutil.which(cmd[0])
    if not exe:
        raise RuntimeError("未找到 FFmpeg 和 ffprobe，请安装后加入 PATH 并重新启动工作台")
    # Capture bounded diagnostics, even when a broken stream floods stderr.
    try:
        with tempfile.TemporaryFile() as log:
            result = subprocess.run(
                [exe, *map(str, cmd[1:])], stdin=subprocess.DEVNULL, stdout=log,
                stderr=log if verbose else subprocess.DEVNULL,
                env={k:v for k,v in os.environ.items() if k.upper() in {
                    "PATH","SYSTEMROOT","WINDIR","TMP","TEMP","TMPDIR","HOME","USERPROFILE",
                    "LANG","LC_ALL","LD_LIBRARY_PATH","DYLD_LIBRARY_PATH","CUDA_VISIBLE_DEVICES"}},
                timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if result.returncode:
                raise RuntimeError("视频处理失败，请检查文件、空间和 FFmpeg 编码支持（需 libx264 与 AAC）")
            log.seek(0)
            data = log.read(2_000_001)
            if len(data) > 2_000_000:
                raise RuntimeError("视频元数据或日志过大，请尝试较短片段")
            return data.decode("utf-8", "replace")
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("处理超时，已停止。请试用更短的录屏或更少的片段") from exc
    except OSError as exc:
        raise RuntimeError("无法运行 FFmpeg，请检查文件路径与权限") from exc


def _input(source):
    path = Path(source).resolve()
    if not path.is_file() or str(path).startswith(("\\\\", "//")):
        raise ValueError("请选择本机上的普通视频文件")
    return path


def _number(value):
    try:
        f = float(Fraction(str(value)))
        return f if math.isfinite(f) and f > 0 else 0.0
    except (ValueError, ZeroDivisionError, OverflowError):
        return 0.0


def _probe(path):
    data = _run(["ffprobe", "-v", "error", *_LOCAL, "-of", "json", "-show_entries",
                 "format=duration:stream=codec_type,width,height,duration,avg_frame_rate,r_frame_rate:"
                 "stream_disposition=attached_pic:stream_tags=rotate:stream_side_data=rotation",
                 "-i", path], 18)
    try:
        info = json.loads(data)
    except ValueError as exc:
        raise RuntimeError("无法读取视频信息") from exc
    streams = info.get("streams", [])
    video = next((x for x in streams if x["codec_type"] == "video"
                  and not x.get("disposition", {}).get("attached_pic")), None)
    if not video:
        raise ValueError("此文件没有可用的视频轨道")
    seconds = _number(video.get("duration")) or _number(info.get("format", {}).get("duration"))
    width, height = video.get("width", 0), video.get("height", 0)
    if seconds < .04 or seconds > 21600 or not 0 < width * height <= 4096 * 2160:
        raise ValueError("支持 0.04 秒至 6 小时、最高约 4K 的本地视频")
    rotation = next((s["rotation"] for s in video.get("side_data_list", []) if "rotation" in s),
                    video.get("tags", {}).get("rotate", 0))
    if int(float(rotation)) % 180 == 90:
        width, height = height, width
    fps = _number(video.get("avg_frame_rate")) or _number(video.get("r_frame_rate"))
    audio = sum(x["codec_type"] == "audio" for x in streams)
    return dict(duration=round(seconds, 3), width=width, height=height, fps=round(fps, 3),
                has_audio=bool(audio), warnings=["多音轨素材仅处理第一条音轨，请检查是否含人声"] if audio > 1 else [])


def _quiet(source, seconds):
    report = _run([*_FFMPEG, "-v", "info", "-nostats", *_LOCAL, "-i", source,
                   "-map", "0:a:0", "-vn", "-sn", "-dn", "-t", str(seconds), "-af",
                   "aresample=16000,asetpts=PTS-STARTPTS,silencedetect=noise=-42dB:d=0.8",
                   "-f", "null", "-"], 75, verbose=True)
    parts, start = [], None
    for kind, val in re.findall(r"\[silencedetect[^\]]*\]\s+silence_(start|end):\s*([0-9.]+)", report):
        pos = min(seconds, round(float(val), 3))
        if kind == "start":
            start = pos
        elif start is not None and pos > start:
            parts.append([start, pos])
            start = None
    return parts


def _csv(path, rows):
    with path.open("x", newline="", encoding="utf-8-sig") as stream:
        csv.writer(stream).writerows(rows)


def _publish(stage, out, names):
    for name in names:
        if (out / name).exists():
            raise RuntimeError("输出文件重名，已停止写入")
    for name in names:
        (stage / name).rename(out / name)


def inspect_video(source: Path, out: Path) -> dict:
    """Return sampled timestamps and quiet intervals (seconds). Never auto-cut silence."""
    source, out = _input(source), Path(out)
    result = _probe(source)
    seconds, warnings = result["duration"], result["warnings"]
    ident = secrets.token_hex(6)
    frames, silences = [], []
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp)
        count = min(8, max(3, math.ceil(seconds / 8)))
        for i in range(count):
            # Stay one frame away from EOF. The timestamps are seek positions.
            pos = min(seconds * (i + .5) / count, max(0, seconds - 1 / (result["fps"] or 24)))
            pos = round(pos, 3)
            if frames and pos == frames[-1]["time"]:
                continue
            name = f"frame-{ident}-{i+1:02}.jpg"
            try:
                _run([*_FFMPEG, "-v", "error", "-ss", pos, *_LOCAL, "-threads", 2, "-i", source,
                      "-map", "0:V:0", "-frames:v", 1, "-an", "-sn", "-dn", "-vf",
                      "scale='min(1920,iw)':-2", "-q:v", 2, "-threads", 1, "-update", 1,
                      stage / name], 12)
            except RuntimeError:
                warnings.append("未能完整提取预览帧，仍可手动选择片段")
                break
            if (stage / name).is_file() and (stage / name).stat().st_size:
                frames.append(dict(file=name, time=pos))
        if result["has_audio"]:
            if seconds > 1800:
                warnings.append("长录屏仅分析前 30 分钟的静音")
            try:
                silences = _quiet(source, min(1800, seconds))
            except RuntimeError:
                warnings.append("无法检测静音，已保留原始音轨")
        else:
            warnings.append("原片没有音轨")
        if silences:
            warnings.append("静音可能是玩法或叙事留白，仅标记，不自动删除")
        timeline = f"analysis-{ident}.csv"
        _csv(stage / timeline, [["类型", "原片开始秒", "原片结束秒", "文件"],
                                *[["预览帧", f["time"], "", f["file"]] for f in frames],
                                *[["静音候选", a, b, ""] for a, b in silences]])
        _publish(stage, out, [timeline] + [f["file"] for f in frames])
    return dict(**result, frames=frames, silences=silences, timeline=timeline)


def _ranges(ranges, duration=21600):
    if not isinstance(ranges, (list, tuple)) or not 1 <= len(ranges) <= _MAX_PIECES:
        raise ValueError(f"请按播放顺序选择 1 至 {_MAX_PIECES} 个片段")
    checked = []
    for pair in ranges:
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                or not all(type(v) in (int, float) and 0 <= v <= duration for v in pair)):
            raise ValueError("片段起止点须为原片范围内的秒数")
        a, b = (round(float(v), 3) for v in pair)
        if round(b - a, 3) < .08:
            raise ValueError("每段请至少保留 0.08 秒，结束位置应晚于开始位置")
        checked.append([a, b])
    if sum(round((b - a) * 1000) for a, b in checked) > 1_800_000:
        raise ValueError("一次粗剪总时长请控制在 30 分钟以内")
    return checked


def render_roughcut(source: Path, out: Path, ranges: list[list[float]]) -> dict:
    """Join precisely the requested intervals, in order, including deliberate repeats."""
    source, out = _input(source), Path(out)
    info = _probe(source)
    selected = _ranges(ranges, info["duration"])
    ident = "roughcut-" + secrets.token_hex(6)
    filename, timeline = ident + ".mp4", ident + ".csv"
    out.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + 900
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp)
        # Sequential intermediates bound decoder RAM, even with 24 ranges from 4K footage.
        # PCM avoids an AAC priming delay at each cut. Only the final mux encodes audio.
        rows = [["片段序号", "原片开始秒", "原片结束秒", "计划粗剪开始秒", "计划粗剪结束秒"]]
        manifest, cursor = [], 0
        for idx, (start, end) in enumerate(selected, 1):
            part = f"part{idx:02}.mkv"
            length = round(end - start, 3)
            audio = ["-an"]
            if info["has_audio"]:
                audio = ["-map", "0:a:0", "-c:a", "pcm_s16le", "-ac", 2, "-ar", 48000,
                         "-af", f"aresample=48000:async=1:first_pts=0,apad,atrim=duration={length}"]
            _run([*_FFMPEG, "-v", "error", "-ss", start, "-t", length, *_LOCAL,
                  "-threads", 3, "-i", source, "-map", "0:V:0", "-sn", "-dn", "-map_metadata", -1,
                  "-map_chapters", -1, "-vf", "setpts=PTS-STARTPTS,pad=ceil(iw/2)*2:ceil(ih/2)*2",
                  "-c:v", "libx264", "-threads", 4, "-preset", "veryfast", "-crf", 18,
                  "-pix_fmt", "yuv420p", *audio, "-t", length, stage / part],
                 max(1, deadline - time.monotonic()))
            _probe(stage / part)  # reject any empty segment rather than silently dropping it
            manifest.append(f"file {part}\nduration {length}\n")
            new_pos = round(cursor + length, 3)
            rows.append([idx, start, end, cursor, new_pos])
            cursor = new_pos
        # The manifest only contains generated ASCII basenames, never user paths.
        listing = stage / "cuts.txt"
        listing.write_text("".join(manifest), encoding="ascii")
        audio = ["-map", "0:a:0", "-c:a", "aac", "-b:a", "192k"] if info["has_audio"] else ["-an"]
        _run([*_FFMPEG, "-v", "error", "-protocol_whitelist", "file", "-f", "concat", "-safe", 1,
              "-i", listing, "-map", "0:v:0", "-c:v", "copy", *audio, "-map_metadata", -1,
              "-map_chapters", -1, "-movflags", "+faststart", stage / filename],
             max(1, deadline - time.monotonic()))
        cut = _probe(stage / filename)
        cut["warnings"].extend(info["warnings"])
        if abs(cut["duration"] - cursor) > .05:
            cut["warnings"].append("片段按帧取整，导入后请对齐转场和字幕")
        _csv(stage / timeline, rows)
        _publish(stage, out, [filename, timeline])
    return dict(**cut, file=filename, timeline=timeline, ranges=selected)


def _ms(stamp):
    match = _CUE.fullmatch(stamp.strip())
    if not match:
        raise ValueError("无法识别 SRT 时间码，请检查小时、分钟、秒和毫秒")
    h, m, s, ms = map(int, match.groups())
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def _stamp(ms):
    seconds, tail = divmod(ms, 1000)
    minutes, sec = divmod(seconds, 60)
    hours, minute = divmod(minutes, 60)
    return f"{hours:02}:{minute:02}:{sec:02},{tail:03}"


def retime_srt(text: str, ranges: list[list[float]]) -> str:
    """Clip and remap existing SRT against the selected (unrounded-to-frame) edit points."""
    selected = _ranges(ranges)
    if not isinstance(text, str) or len(text) > 1_000_000:
        raise ValueError("请输入不超过 100 万字符的 SRT 文本")
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    cues = []
    for block in re.split(r"\n[ \t]*\n+", text):
        lines = block.strip().splitlines()
        if lines and lines[0].strip().isdigit():
            lines.pop(0)
        if len(lines) < 2 or lines[0].count("-->") != 1:
            raise ValueError("请检查 SRT 的编号、时间码与字幕行")
        a, b = map(_ms, lines[0].split("-->"))
        if a >= b:
            raise ValueError("字幕结束时间必须晚于开始时间")
        cues.append((a, b, "\n".join(lines[1:])))
    cues.sort(key=lambda x: x[0])
    output, cursor = [], 0
    for a, b in selected:
        start, end = round(a * 1000), round(b * 1000)
        for left, right, body in cues:
            if left >= end:
                break
            if right <= start:
                continue
            begin = cursor + max(start, left) - start
            finish = cursor + min(end, right) - start
            output.append(f"{len(output)+1}\n{_stamp(begin)} --> {_stamp(finish)}\n{body}\n")
        cursor += end - start
    return "\n".join(output)
