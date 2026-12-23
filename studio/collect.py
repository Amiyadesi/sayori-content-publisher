"""Read-only public discovery and local stats. No OAuth, browser cookies or arbitrary fetch URLs."""
from __future__ import annotations

import csv
import datetime as dt
import email.utils
import hashlib
import io
import json
import os
import re
import statistics
import unicodedata
import urllib.error
import urllib.parse as parse
import urllib.request as http
import xml.etree.ElementTree as xml
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from functools import lru_cache

_MAX_BYTES = 8 * 1024 * 1024
_SOURCES = {"github", "youtube", "blog"}
_HOSTS = {"api.github.com", "www.googleapis.com", "blog.sayori.org"}
_NUMBERS = {
    "views": ("播放量", "播放", "总播放", "总播放量", "累计播放", "播放数", "观看次数", "观看数", "观看量",
              "浏览量", "阅读量", "播放或阅读", "views", "view count", "video views", "reads"),
    "likes": ("赞", "点赞", "点赞数", "点赞量", "获赞", "likes", "like count"),
    "comments": ("评论", "评论量", "评论数", "回复", "评论次数", "comments", "comment count", "comments added"),
    "favorites": ("藏", "收藏", "收藏量", "收藏数", "收藏次数", "favorites", "saves"),
    "coins": ("币", "投币", "投币量", "投币数", "coins"),
    "feedback": ("有效反馈", "有效反馈人数", "feedback", "qualified feedback"),
    "followers": ("新增关注", "涨粉", "涨粉量", "新增粉丝", "涨粉数", "粉丝增量", "新增订阅", "新增订阅人数",
                  "新关注", "new followers", "subscribers gained", "followers gained"),
    "minutes": ("投入分钟", "制作分钟", "制作时长分钟", "minutes", "work minutes"),
    "clicks": ("外链点击", "外链点击量", "clicks", "link clicks"),
    "plays": ("可归因试玩", "归因试玩", "attributed plays", "plays"),
    "stars": ("star", "stars", "stargazers count"),
    "tracked": ("Steam 已跟踪访问", "tracked visits"),
    "wishlists": ("归因愿望单", "attributed wishlists"),
}
_TITLES = ("标题", "视频标题", "稿件名称", "稿件标题", "作品标题", "投稿标题", "作品名称", "作品或仓库",
           "笔记标题", "文章标题", "视频名称", "动态内容", "title", "video title", "post title")
_DATE = ("发布日期", "发布时间", "上传时间", "投稿时间", "稿件发布时间", "视频发布时间", "原日期或期号",
         "视频发布日期", "date", "published", "published at", "video publish time")
_PLATFORM = ("平台", "平台或项目", "platform", "channel")
_URL = ("帖子链接", "视频链接", "笔记链接", "作品链接", "链接", "稿件链接", "url", "link", "video url")
_VIDEO_ID = ("bvid", "bv号", "bv", "稿件bvid", "video id", "视频id", "content")
_CONTENT_ID = ("内容id", "content id", "post id", "id")
_KINDS = {"blog": "长文", "github": "项目页", "shorts": "竖屏短片",
          "bilibili_video": "视频", "youtube_video": "视频"}
_PLATFORMS = {
    "bilibili_video": ("B站", "B站视频", "哔哩哔哩", "bilibili video", "bilibili"),
    "bilibili": ("B站动态", "bilibili dynamic"),
    "youtube_video": ("youtube", "yt", "YouTube 视频", "youtube video"),
    "youtube": ("YouTube 动态", "YouTube Community"),
    "shorts": ("YouTube Shorts", "shorts"),
    "github": ("github",), "blog": ("blog", "个人博客", "博客"),
    "itchio": ("itch.io", "itchio"), "x": ("x", "twitter"), "bluesky": ("bluesky", "bsky"),
    "reddit": ("reddit",), "xiaohongshu": ("小红书", "xiaohongshu", "xhs", "rednote"),
    "indienova": ("indienova",), "xiaoheihe": ("小黑盒", "xiaoheihe", "heybox"),
    "taptap": ("TapTap",), "godothub": ("godothub",), "discord": ("discord",),
    "steam": ("steam",), "kofi": ("Ko-fi",), "afdian": ("爱发电", "afdian"),
    "linuxdo": ("LINUX DO",), "nodeloc": ("NodeLoc",),
}


def _norm(text):
    return re.sub(r"[^0-9a-z\u3400-\u9fff]+", "", unicodedata.normalize("NFKC", str(text)).lower())


_ALIASES = {_norm(a): k for k, values in _PLATFORMS.items() for a in values}


def _tidy(value, limit=300):
    return " ".join(str(value or "").split())[:limit]


def _count(value):
    """Do not confuse a hidden metric with a measured zero or a percentage."""
    if value is None:
        return None
    s = unicodedata.normalize("NFKC", str(value)).replace(" ", "").strip().lower()
    if "," in s:
        if not re.fullmatch(r"\d{1,3}(?:,\d{3})+", s):
            return None
        s = s.replace(",", "")
    m = re.fullmatch(r"(\d{1,16}(?:\.\d{1,6})?)([千k万w亿m]?)", s)
    if not m:
        return None
    try:
        n = Decimal(m[1]) * {"": 1, "千": 1000, "k": 1000, "万": 10000, "w": 10000,
                             "m": 1000000, "亿": 100000000}[m[2]]
        if n == int(n) and n < 2**53:
            return int(n)
    except (ValueError, InvalidOperation):
        pass
    return None


def _date(value):
    s = _tidy(value, 70)
    m = re.match(r"^(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})(?:日|[T\s]|$)", s)
    try:
        if m:
            return dt.date(*map(int, m.groups())).isoformat()
        if re.fullmatch(r"[a-zA-Z]{3,9} \d{1,2},? \d{4}", s):
            return dt.datetime.strptime(s[:3] + s[s.index(" "):].replace(",", ""), "%b %d %Y").date().isoformat()
        return email.utils.parsedate_to_datetime(s).date().isoformat()
    except (ValueError, TypeError, OverflowError):
        return ""


def _url(value):
    """Keep publicly useful destinations only. These URLs are never fetched."""
    s = _tidy(value, 2000)
    try:
        u = parse.urlsplit(s)
        host = u.hostname or ""
        if u.scheme not in ("https", "http") or not host or u.username or u.password or u.port:
            return ""
        if not re.fullmatch(r"[a-z0-9.-]+", host) or "\\" in s or re.search(r"\s", s):
            return ""
        if host == "diary.sayori.org" or "/posts/sayori-diary" in parse.unquote(u.path).lower():
            return ""
        if host in ("youtu.be", "www.youtube.com", "youtube.com", "m.youtube.com"):
            value = (parse.parse_qs(u.query).get("v") or [u.path.strip("/").split("/")[-1]])[0]
            if re.fullmatch(r"[a-zA-Z0-9_-]{11}", value):
                return "https://www.youtube.com/watch?v=" + value
        if host in ("www.bilibili.com", "bilibili.com", "m.bilibili.com"):
            match = re.search(r"/video/(BV[a-zA-Z0-9]{10})(?:/|$)", u.path)
            if match:
                return "https://www.bilibili.com/video/" + match[1] + "/"
        # Never keep analytics, signatures, fragments or other query values.
        return parse.urlunsplit((u.scheme, host, u.path, "", ""))
    except ValueError:
        return ""


def _row(platform, title, link, date, source, *, window="lifetime", kind="",
         external_id="", **numbers):
    title = _tidy(title)
    link = _url(link)
    day = _date(date)
    kind = _tidy(kind, 60) or _KINDS.get(platform, "内容")
    identity = link.rstrip("/") or _tidy(external_id, 150) or (title + "|" + day + "|" + kind)
    token = "|".join((platform, window, identity)).encode()
    return {
        "id": hashlib.sha256(token).hexdigest()[:24], "platform": platform,
        "title": title, "url": link, "date": day, "window": window, "kind": kind,
        "source": source, "collected_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        **{k: _count(numbers.get(k)) for k in _NUMBERS},
    }


class _NoFollow(http.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _Issue(Exception):
    """Messages safe to show in a local dashboard."""


def _read(host, path, params=None, *, key=""):
    if host not in _HOSTS or (key and host != "www.googleapis.com"):
        raise _Issue("来源未启用")
    url = "https://" + host + path + (("?" + parse.urlencode(params)) if params else "")
    headers = {"User-Agent": "SayoriPublisher/1.0 (+https://sayori.org/)"}
    if host == "api.github.com":
        headers["Accept"] = "application/vnd.github+json"
    if key:
        headers["X-Goog-Api-Key"] = key
    req = http.Request(url, headers=headers, method="GET")
    with http.build_opener(_NoFollow()).open(req, timeout=9) as response:
        data = response.read(_MAX_BYTES + 1)
        if len(data) > _MAX_BYTES:
            raise _Issue("返回文件过大")
        return data


def _blog():
    data = _read("blog.sayori.org", "/rss.xml").decode("utf-8-sig")
    if re.search(r"<!\s*(?:doctype|entity)", data, re.I):
        raise _Issue("订阅源含不支持的声明")
    root = xml.fromstring(data)
    for node in root.iter():
        node.tag = node.tag.rsplit("}", 1)[-1]
    nodes = root.findall(".//item") or root.findall(".//entry")
    if not nodes and root.tag not in ("rss", "feed"):
        raise _Issue("未识别到 RSS 或 Atom")
    out = []
    for node in nodes[:50]:
        link = node.find("link")
        raw = ((link.text or link.get("href")) if link is not None else "") or ""
        url = _url(parse.urljoin("https://blog.sayori.org/", raw))
        page = parse.urlsplit(url)
        title = node.findtext("title")
        if not _tidy(title) or page.hostname != "blog.sayori.org" or not page.path.startswith("/posts/"):
            continue
        out.append(_row("blog", title, url, node.findtext("pubDate") or node.findtext("published")
                        or node.findtext("updated"), "rss"))
    return out


def _github():
    user = os.getenv("GITHUB_USER", "Amiyadesi").strip()
    if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", user):
        raise _Issue("请检查 GITHUB_USER")
    repos = json.loads(_read("api.github.com", f"/users/{user}/repos",
                            {"type": "owner", "sort": "pushed", "direction": "desc", "per_page": 100}))
    if not isinstance(repos, list):
        raise _Issue("未识别到公开仓库列表")
    out = []
    for r in repos:
        if r.get("private") is not False or r.get("fork") or r.get("archived"):
            continue
        name = r.get("name", "")
        if not re.fullmatch(r"[\w.-]{1,100}", name):
            continue
        out.append(_row("github", name, f"https://github.com/{user}/{name}", r.get("pushed_at"),
                        "github_public", stars=r.get("stargazers_count")))
    return out


def _youtube():
    key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not key:
        raise _Issue("缺 YOUTUBE_API_KEY，亦可直接导入 YouTube Studio CSV")
    handle = os.getenv("YOUTUBE_HANDLE", "@Amiya_desi").strip()
    if not re.fullmatch(r"@?[\w.·-]{1,70}", handle):
        raise _Issue("请检查 YOUTUBE_HANDLE")

    def fetch(endpoint, **params):
        return json.loads(_read("www.googleapis.com", "/youtube/v3/" + endpoint, params, key=key))["items"]

    channels = fetch("channels", forHandle=handle, part="contentDetails")
    if not channels:
        raise _Issue("未找到该 YouTube 频道，请检查 YOUTUBE_HANDLE")
    playlist = channels[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    videos = fetch("playlistItems", part="contentDetails", playlistId=playlist, maxResults=50)
    ids = [x.get("contentDetails", {}).get("videoId", "") for x in videos]
    ids = [v for v in ids if re.fullmatch(r"[a-zA-Z0-9_-]{11}", v)]
    if not ids:
        return []
    out = []
    for v in fetch("videos", part="snippet,statistics,status", id=",".join(ids)):
        if v.get("status", {}).get("privacyStatus") != "public" or v["id"] not in ids:
            continue
        s, stats = v["snippet"], v.get("statistics", {})
        if s.get("channelId") != channels[0]["id"]:
            continue
        out.append(_row("youtube_video", s["title"], "https://www.youtube.com/watch?v=" + v["id"],
                        s["publishedAt"], "youtube_api", views=stats.get("viewCount"),
                        likes=stats.get("likeCount"), comments=stats.get("commentCount")))
    return out


def _unique(rows):
    merged = {}
    for row in rows:
        prior = merged.get(row["id"], {})
        if prior.get("snapshot_date", "") > row.get("snapshot_date", ""):
            continue
        merged[row["id"]] = row
    return list(merged.values())


def collect(sources: list[str]) -> dict:
    """One read per selected source, except the YouTube channel's 3-step public lookup."""
    if not isinstance(sources, list) or not all(isinstance(s, str) for s in sources):
        raise ValueError("请选择数据来源列表")
    rows, errors = [], []
    for source in dict.fromkeys(sources):
        if source not in _SOURCES:
            errors.append("跳过未支持的数据来源")
            continue
        try:
            items = {"blog": _blog, "github": _github, "youtube": _youtube}[source]()
            rows.extend(items)
            if not items:
                errors.append(source + " 本次未返回可用公开内容")
        except _Issue as exc:
            errors.append(f"{source} · {exc}")
        except urllib.error.HTTPError as exc:
            errors.append(f"{source} · HTTP {exc.code}，请检查访问权限或配额")
            exc.close()
        except (OSError, urllib.error.URLError):
            errors.append(f"{source} · 网络连接失败，请稍后重试或导入 CSV")
        except (ValueError, KeyError, IndexError, TypeError, AttributeError, xml.ParseError):
            errors.append(f"{source} · 无法解析返回的数据，请检查配置或稍后重试")
    return {"items": _unique(rows), "errors": errors}


@lru_cache(maxsize=96)
def _keys(aliases, prefix):
    return tuple(_norm(prefix + name) for name in aliases)


def _pick(row, aliases, prefix=""):
    for name in _keys(aliases, prefix):
        value = row.get(name, "")
        if value:
            return value
    return ""


def _platform(raw, row, url, vid):
    name = _norm(raw.split("·", 1)[0])
    if name in _ALIASES:
        return _ALIASES[name]
    host = parse.urlsplit(url).hostname or ""
    if re.fullmatch(r"BV[a-zA-Z0-9]{10}", vid) or any(k in row for k in ["投币", "投币数", "投币量", "bvid", "bv号"]):
        return "bilibili_video"
    if "笔记标题" in row or "笔记链接" in row:
        return "xiaohongshu"
    if ("videotitle" in row and ("content" in row or "videopublishtime" in row)) or (
            re.fullmatch(r"[a-zA-Z0-9_-]{11}", vid) and ("视频标题" in row or "videoid" in row)):
        return "youtube_video"
    for suffix, platform in (("bilibili.com", "bilibili_video"), ("youtube.com", "youtube_video"),
                             ("github.com", "github"), ("itch.io", "itchio"), ("blog.sayori.org", "blog"),
                             ("xiaohongshu.com", "xiaohongshu"), ("reddit.com", "reddit"),
                             ("indienova.com", "indienova"), ("x.com", "x")):
        if host == suffix or host.endswith("." + suffix):
            return platform
    return "other"


def _csv_rows(row):
    raw = _pick(row, _PLATFORM)
    title = _pick(row, _TITLES)
    vid = _pick(row, _VIDEO_ID)
    if title.lower() in ("总计", "合计", "全部", "total", "totals") or vid.lower() in ("total", "合计", "总计"):
        return
    supplied = _pick(row, _URL)
    if re.search(r"diary\.sayori\.org|/posts/sayori-diary", parse.unquote(supplied), re.I):
        return
    link = _url(supplied)
    platform = _platform(raw, row, link, vid)
    if not link:
        if platform == "bilibili_video" and re.fullmatch(r"BV[a-zA-Z0-9]{10}", vid):
            link = "https://www.bilibili.com/video/" + vid + "/"
        if platform in {"youtube_video", "shorts"} and re.fullmatch(r"[a-zA-Z0-9_-]{11}", vid):
            link = "https://www.youtube.com/watch?v=" + vid
    kind = _pick(row, ("形态", "稿件类型", "format", "kind"))
    metric = _pick(row, ("指标", "metric"))
    account = not title and raw and metric
    if account:
        title, kind = raw + " · " + metric, "账号快照"
    if not title:
        return
    if "fork" in metric.lower():
        kind = "fork"
    base = _pick(row, _CONTENT_ID) or vid
    date = _pick(row, _DATE)
    snapshot = _date(_pick(row, ("快照日", "snapshot date")))
    wide = [d for d in ("d2", "d7", "d28") if any(_norm(d + k) in row for k in
            ("播放或阅读", "有效反馈", "views", "followers gained", "新增关注", "外链点击", "可归因试玩"))]
    explicit = _norm(_pick(row, ("窗口", "观察窗口", "window")))
    for prefix in wide or [""]:
        numbers = {k: _count(_pick(row, v, prefix if k != "minutes" else "")) for k, v in _NUMBERS.items()}
        if wide and not any(v is not None for k, v in numbers.items() if k != "minutes"):
            continue
        if metric and not wide:
            value = _count(_pick(row, ("数值", "value")))
            numbers["metric_value"] = value
            if metric.lower().startswith("star"):
                numbers["stars"] = value
            if metric in ("累计播放", "播放量", "播放", "views", "Views"):
                numbers["views"] = value
        window = prefix or (explicit if explicit in ("d2", "d7", "d28") else "lifetime")
        rec = _row(platform, title, link, date, "csv", window=window, kind=kind, external_id=base, **numbers)
        if account:
            rec["id"] = hashlib.sha256((rec["id"] + "|" + title).encode()).hexdigest()[:24]
        if metric:
            rec["metric"] = _tidy(metric, 55)
            rec["metric_value"] = numbers.get("metric_value")
        if snapshot:
            rec["snapshot_date"] = snapshot
        if base:
            rec["content_id"] = _tidy(base, 150)
        yield rec


def parse_csv(raw: bytes) -> list[dict]:
    """Accept local exports only. Never try to dereference a link inside a CSV."""
    if not isinstance(raw, bytes) or not raw or len(raw) > _MAX_BYTES:
        raise ValueError("请选择非空的 CSV 文件，最多 8 MiB")
    codecs = ("utf-16",) if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else ("utf-8-sig", "gb18030")
    for codec in codecs:
        try:
            text = raw.decode(codec)
            break
        except UnicodeError:
            continue
    else:
        raise ValueError("编码无法识别，请另存为 UTF-8 CSV")
    if "\x00" in text:
        raise ValueError("请先将文件另存为 CSV")
    # Some exports prepend metadata or use a tab/semicolon separated locale.
    candidates = {_norm(k) for k in _TITLES}
    reader = None
    for sep in (",", "\t", ";"):
        stream = csv.reader(io.StringIO(text, newline=""), delimiter=sep, strict=True)
        try:
            for _ in range(12):
                header = [_norm(v) for v in next(stream)]
                if 2 <= len(header) <= 180 and candidates.intersection(header):
                    reader = stream
                    break
        except (StopIteration, csv.Error):
            pass
        if reader is not None:
            break
    if reader is None:
        raise ValueError("未找到标题列，请使用“标题”“稿件标题”“笔记标题”或“Video title”等常规表头")
    results = []
    try:
        for i, line in enumerate(reader, 1):
            if i > 20000:
                raise ValueError("单次最多导入两万行，请拆分后再导入")
            if not any(v.strip() for v in line):
                continue
            if len(line) > len(header) and any(line[len(header):]):
                raise ValueError(f"第 {reader.line_num} 行列数超出表头，请给含逗号的字段加双引号")
            row = {k: v.strip() for k, v in zip(header, line) if k}
            results.extend(_csv_rows(row))
    except csv.Error as exc:
        raise ValueError(f"CSV 第 {reader.line_num} 行格式错误") from exc
    if not results:
        raise ValueError("未找到有标题的内容行或已填写的复盘指标，请检查导出文件")
    return _unique(results)


# Explicit suggestions, not automatic assertions about a build.
_HOOKS = [
    (r"watchkeeper|守望|/watchkeeper", "守望", "如果只能守住一件东西，你会保住什么？",
     "同一房间先看未来，回到现在尝试固定物件，再拍一次同角度变化，停在最终解法前"),
    (r"delaytrace|延迟追迹|godot-hub-jam", "延迟追迹", "如果三秒前的自己追上来了，该往哪跑？",
     "核对三秒分支，先录追上自己的结果，再用折返前后的两帧展示原因"),
    (r"retrace|《溯》|^溯(?:\s|$)", "溯", "我停下来的时候，影子在走哪条路？",
     "先让玩家看到转身和停步，再展示回放。明确 Web 和桌面版各自的范围"),
    (r"time-?runner|time.?rewind.?linker|时序链接", "时序链接", "我和回声都不碰开关，能打开门吗？",
     "保留两个端点和感应器同屏实录。只剪出一次局部结果，不透露整关路线"),
    (r"last.minute.echo", "Last Minute Echo", "时间倒退时，谁还在向前走？",
     "观察追兵和诱饵的位置，回放一遍，说明原路线与倒带后的差别"),
    (r"多窗口|multi.?window|muti.?window|window wanderer|unstable world", "多窗口",
     "把鼠标停住，你会注意到哪扇窗口？", "录完整桌面并遮住通知。对照拖动前后，标注平台、团队与原型状态"),
    (r"unfinished little story|未完的小故事|从零开发|devlog #", "小故事",
     "这次改动，玩家不看更新日志能发现吗？", "核对项目归属及可公开版本。录同一处操作前后，保留一个可观察的差异"),
    (r"godot|save.system|存档|游戏开发|jam|游戏|关卡|解谜", "开发",
     "这一步为什么会卡住？", "保留一次失败和一次成功，写明版本、重现条件与仍未解决的问题"),
]


def _hook(item):
    title = _tidy(item.get("title"), 90)
    for pattern, project, question, shot in _HOOKS:
        if re.search(pattern, title + " " + str(item.get("url") or ""), re.I):
            if project == "开发":
                project = title[:30]
            return project, question, shot, True
    return title[:36], "这次我会留下哪一个改动？", "只挑一个有证据的细节，复现前后变化和取舍。没有公开实录就先保留选题", False


def recommend(items: list[dict]) -> list[dict]:
    """Keep measured comparisons within one platform, format and observation window."""
    groups = defaultdict(list)
    clean = {}
    for row in items:
        if not isinstance(row, dict) or not row.get("title") or row.get("kind") in ("账号快照", "fork"):
            continue
        # Official public YouTube API values are display-only, never transformed into scores.
        if row.get("source") == "youtube_api":
            continue
        if not row.get("id") or not row.get("platform"):
            continue
        clean[row["id"]] = row
    for row in clean.values():
        groups[(row["platform"], row.get("kind", ""), row.get("window", "lifetime"))].append(row)
    picks = []
    for (platform, kind, window), series in groups.items():
        views = [_count(r.get("views")) for r in series]
        measured = [v for v in views if v is not None]
        baseline = statistics.median(measured) if len(measured) >= 3 else None
        for row, count in zip(series, views):
            project, q, shot, relevant = _hook(row)
            feed = _count(row.get("feedback"))
            minutes = _count(row.get("minutes"))
            proof = []
            if feed is not None:
                proof.append(f"{feed} 条有效反馈")
                if minutes:
                    proof.append(f"每小时 {feed*60/minutes:.1f} 条")
            if count is not None:
                proof.append(f"播放或阅读 {count}")
                if baseline is not None:
                    proof.append(f"同平台同形态同窗口 {len(measured)} 条中位数 {baseline:g}")
            if _count(row.get("stars")) is not None:
                proof.append(f"{_count(row.get('stars'))} Star，仅作仓库线索")
            if not proof:
                proof.append("没有同口径数据，先用实录验证")
            if window == "lifetime":
                proof.append("累计值受发布时间影响")
            source = _tidy(row["title"], 62)
            label = {"d2": "D2", "d7": "D7", "d28": "D28"}.get(window, "累计")
            reason = f"《{source}》 · {label} · " + "，".join(proof)
            # Prioritize first-hand feedback, then within-group above-median work.
            # Never rank creators by adding likes or views across platforms.
            score = (relevant, bool(feed), window == "d7", baseline is not None and count is not None and count > baseline,
                     window != "lifetime", _date(row.get("date")))
            picks.append((score, project, {"title": project + "｜" + q, "reason": reason, "platform": platform,
                         "url": _url(row.get("url")), "source_id": row["id"], "angle": q, "outline": shot}))
    out, used = [], set()
    for _, project, pick in sorted(picks, key=lambda x: x[0], reverse=True):
        if project in used:
            continue
        used.add(project)
        out.append(pick)
        if len(out) == 8:
            break
    return out
