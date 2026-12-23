"""Small HTTPS clients used only by the application's reviewed send action.

No redirects, implicit proxies, uploads to user-selected domains or automatic retries.
All credentials stay in the process environment. Never return raw platform responses,
exception messages, webhook URLs or signed upload sessions to the caller.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit


class ChannelError(ValueError):
    """Human-readable error which does not include the underlying request."""


_HOSTS = frozenset({
    "discord.com", "api.x.com", "bsky.social", "oauth2.googleapis.com",
    "www.googleapis.com", "youtube.googleapis.com",
})
_WEBHOOK = re.compile(r"https://discord\.com/api/(?:v10/)?webhooks/([0-9]{1,22})/([A-Za-z0-9_.-]+)/?")
_VIDEO_PATH = "/upload/youtube/v3/videos"
_CHUNK = 8 * 1024 * 1024
_MAX_JSON = 2 * 1024 * 1024
_REFRESH = ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")
_PRIVACY = ("private", "unlisted", "public")
_LINK = re.compile(r"""https?://[^\s<>"“”‘’。，！？、；：（）【】「」《》]+""", re.IGNORECASE)
_UNCERTAIN = "未拿到完整发布回执，先去平台核实，再决定是否重发"


def _env(name: str) -> str:
    return os.environ.get("SAYORI_" + name, "").strip()


def available() -> dict[str, bool]:
    """Presence check only. No login or requests."""
    return {
        "youtube_video": bool(_env("YOUTUBE_ACCESS_TOKEN")) or all(map(_env, _REFRESH)),
        "bluesky": bool(_env("BLUESKY_HANDLE") and _env("BLUESKY_APP_PASSWORD")),
        "discord": bool(_WEBHOOK.fullmatch(_env("DISCORD_WEBHOOK"))),
        "x": bool(_env("X_USER_TOKEN")),
    }


def _request(host, path, body, *, method="POST", token="", content_type="application/json",
             headers=None, session=False, chunk=False):
    if host not in _HOSTS or not path.startswith("/") or path.startswith("//"):
        raise ChannelError("非官方接口地址")
    req_headers = {"Content-Type": content_type, "Accept": "application/json",
                   "User-Agent": "SayoriContentPublisher/1.0", **(headers or {})}
    if token:
        if not re.fullmatch(r"[!-~]+", token):
            raise ChannelError("请检查令牌格式")
        req_headers["Authorization"] = "Bearer " + token
    # HTTPSConnection verifies TLS certificates and never follows redirects.
    conn = http.client.HTTPSConnection(host, timeout=180 if chunk else 35)
    try:
        conn.request(method, path, body=body, headers=req_headers)
        response = conn.getresponse()
        code = response.status
        if chunk and code == 308:
            # 308 is also a redirect in ordinary HTTP. Here only an exact
            # Range acknowledgement can advance an existing YouTube session.
            return code, response.getheader("Range", "")
        if code not in (200, 201):
            hint = {
                400: "请检查文案、参数和登录授权",
                401: "请检查账号令牌是否过期",
                402: "请检查接口余额与计费设置",
                403: "请检查账号权限、接口额度或审核状态",
                404: "请检查目标是否仍然存在",
                429: "平台限流，请稍后核对",
            }.get(code, _UNCERTAIN)
            raise ChannelError(f"{host} · HTTP {code} · {hint}")
        if session:
            return code, response.getheader("Location", "")
        raw = response.read(_MAX_JSON + 1)
        if len(raw) > _MAX_JSON:
            raise ChannelError(_UNCERTAIN)
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ChannelError(_UNCERTAIN)
        return code, value
    finally:
        conn.close()


def _post(host, path, data, **kwargs):
    body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
    return _request(host, path, body, **kwargs)[1]


def _field(source, name, pattern):
    value = source.get(name) if isinstance(source, dict) else None
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ChannelError(_UNCERTAIN)
    return value


def _links(text):
    for match in _LINK.finditer(text):
        url = match.group().rstrip(".,;:!?…'")
        for opener, closer in [("(", ")"), ("[", "]"), ("{", "}")]:
            while url.endswith(closer) and url.count(closer) > url.count(opener):
                url = url[:-1]
        try:
            parts = urlsplit(url)
            if parts.hostname and not parts.username and not parts.password:
                yield match.start(), url
        except ValueError:
            continue


def _facets(text):
    result = []
    for pos, url in _links(text):
        start = len(text[:pos].encode("utf-8"))
        result.append({
            "index": {"byteStart": start, "byteEnd": start + len(url.encode("utf-8"))},
            "features": [{"$type": "app.bsky.richtext.facet#link", "uri": url}],
        })
    return result


def _x_weight(text):
    """An estimate for ordinary posts. Joined emoji are counted conservatively."""
    def weight(part):
        return sum(1 if ord(c) <= 0x10ff or 0x2000 <= ord(c) <= 0x200d
                   or 0x2010 <= ord(c) <= 0x201f or 0x2032 <= ord(c) <= 0x2037
                   else 2 for c in part)

    text = unicodedata.normalize("NFC", text)
    cursor = total = 0
    for pos, url in _links(text):
        total += weight(text[cursor:pos]) + 23
        cursor = pos + len(url)
    return total + weight(text[cursor:])


def validate(platform: str, title: str, text: str, video: Path | None,
             options: dict | None = None) -> None:
    """Offline checks. No access to credentials or network."""
    if options is None:
        options = {}
    if not isinstance(options, dict) or not isinstance(text, str) or not isinstance(title, str):
        raise ChannelError("标题、正文或选项格式无效")
    if platform not in ("youtube_video", "discord", "bluesky", "x"):
        raise ChannelError("这个目标请使用手动发布包")
    if platform == "youtube_video":
        if options.get("privacy") not in _PRIVACY:
            raise ChannelError("请明确选择 YouTube 可见性")
        for opt in ("made_for_kids", "synthetic_media", "notify_subscribers"):
            if opt in options and not isinstance(options[opt], bool):
                raise ChannelError("请检查 YouTube 声明和通知设置")
        if not title.strip() or len(title) > 100 or len(text) > 5000 or re.search("[<>]", title + text):
            raise ChannelError("YouTube 标题需 1–100 字，简介至多 5000 字，两者不能含尖括号")
        try:
            if not video or Path(video).suffix.lower() != ".mp4":
                raise ChannelError("请选剪映导出的本地 MP4")
            path = Path(video)
            if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 256 * 1024**3:
                raise ChannelError("请检查本地 MP4 文件及大小")
        except (OSError, TypeError):
            raise ChannelError("无法访问本地 MP4 文件") from None
    elif not text.strip():
        raise ChannelError("文字帖正文不能为空")
    elif platform == "discord" and len(text.encode("utf-16-le")) > 4000:
        raise ChannelError("Discord 正文超过本地 2000 字限制")
    elif platform == "bluesky" and len(text) > 300:
        raise ChannelError("Bluesky 正文超过本地 300 字限制")
    elif platform == "x" and _x_weight(text) > 280:
        raise ChannelError("X 正文估算超过 280 个加权字符，请缩短或手动核对")


def _discord(text):
    match = _WEBHOOK.fullmatch(_env("DISCORD_WEBHOOK"))
    if not match:
        raise ChannelError("请检查 Discord Webhook 格式")
    hook, key = match.groups()
    data = _post("discord.com", f"/api/v10/webhooks/{hook}/{key}?wait=true",
                 {"content": text, "allowed_mentions": {"parse": []}})
    mid = _field(data, "id", r"\d{1,22}")
    guild = data.get("guild_id") or _env("DISCORD_GUILD_ID")
    channel = data.get("channel_id")
    url = ""
    if all(isinstance(v, str) and re.fullmatch("[0-9]{1,22}", v) for v in (guild, channel)):
        url = f"https://discord.com/channels/{guild}/{channel}/{mid}"
    return {"id": mid, "url": url}


def _bluesky(text):
    login = _post("bsky.social", "/xrpc/com.atproto.server.createSession", {
        "identifier": _env("BLUESKY_HANDLE").lstrip("@"),
        "password": _env("BLUESKY_APP_PASSWORD"),
    })
    did = _field(login, "did", r"did:[a-z0-9]+:[a-zA-Z0-9._:%-]+")
    jwt = _field(login, "accessJwt", r"[!-~]+")
    record = {
        "$type": "app.bsky.feed.post", "text": text,
        "createdAt": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
    }
    facets = _facets(text)
    if facets:
        record["facets"] = facets
    data = _post("bsky.social", "/xrpc/com.atproto.repo.createRecord", {
        "repo": did, "collection": "app.bsky.feed.post", "record": record,
    }, token=jwt)
    uri = _field(data, "uri", re.escape(f"at://{did}/app.bsky.feed.post/") + r"[A-Za-z0-9_-]+")
    return {"id": uri, "url": f"https://bsky.app/profile/{did}/post/{uri.rsplit('/', 1)[1]}"}


def _x(text):
    data = _post("api.x.com", "/2/tweets", {"text": text}, token=_env("X_USER_TOKEN"))
    identifier = _field(data.get("data"), "id", r"[0-9]{1,22}")
    return {"id": identifier, "url": f"https://x.com/i/web/status/{identifier}"}


def _google_token():
    token = _env("YOUTUBE_ACCESS_TOKEN")
    if token:
        return token
    fields = dict(zip(("client_id", "client_secret", "refresh_token"), map(_env, _REFRESH)))
    fields["grant_type"] = "refresh_token"
    data = _request("oauth2.googleapis.com", "/token", urlencode(fields).encode("ascii"),
                    content_type="application/x-www-form-urlencoded")[1]
    return _field(data, "access_token", r"[!-~]+")


def _youtube(title, text, video, options):
    status = {"privacyStatus": options["privacy"]}
    for opt, name in [("made_for_kids", "selfDeclaredMadeForKids"),
                      ("synthetic_media", "containsSyntheticMedia")]:
        if opt in options:
            status[name] = options[opt]
    metadata = {"snippet": {"title": title, "description": text}, "status": status}
    notify = "true" if options.get("notify_subscribers") else "false"
    with Path(video).open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        token = _google_token()
        location = _post("www.googleapis.com",
                         f"{_VIDEO_PATH}?uploadType=resumable&part=snippet,status&notifySubscribers={notify}",
                         metadata, token=token, session=True,
                         headers={"X-Upload-Content-Length": str(size),
                                  "X-Upload-Content-Type": "video/mp4"})
        parts = urlsplit(location)
        if (parts.scheme != "https" or parts.netloc not in ("www.googleapis.com", "youtube.googleapis.com")
                or parts.path != _VIDEO_PATH or not parts.query or parts.fragment):
            raise ChannelError("Google 返回的上传会话地址无效，已停止")
        offset = 0
        while offset < size:
            chunk = stream.read(min(size - offset, _CHUNK))
            if not chunk:
                raise ChannelError("文件在上传过程中发生变化，已停止")
            end = offset + len(chunk) - 1
            code, result = _request(parts.netloc, parts.path + "?" + parts.query,
                                    chunk, method="PUT", token=token, chunk=True,
                                    content_type="video/mp4",
                                    headers={"Content-Range": f"bytes {offset}-{end}/{size}"})
            if code == 308:
                if result != f"bytes=0-{end}" or end + 1 == size:
                    raise ChannelError("上传进度回执不符，已停止，请先到频道核实")
                offset = end + 1
                continue
            if end + 1 != size:
                raise ChannelError(_UNCERTAIN)
            vid = _field(result, "id", r"[a-zA-Z0-9_-]{1,64}")
            actual = result.get("status", {})
            visibility = actual.get("privacyStatus") if isinstance(actual, dict) else None
            return {"id": vid, "url": f"https://www.youtube.com/watch?v={vid}",
                    "privacy": visibility if visibility in _PRIVACY else "unknown"}
    raise ChannelError(_UNCERTAIN)


def send(platform: str, title: str, text: str, video: Path | None, options: dict | None = None) -> dict:
    """Send exactly the reviewed text or video. The caller owns consent and deduplication."""
    validate(platform, title, text, video, options)
    if not available()[platform]:
        raise ChannelError("发布凭证未配置，请使用手动发布包")
    try:
        if platform == "youtube_video":
            return _youtube(title, text, video, options)
        return {"bluesky": _bluesky, "discord": _discord, "x": _x}[platform](text)
    except ChannelError:
        raise
    except (ValueError, OSError, TypeError, http.client.HTTPException, RecursionError):
        # Lower-level exceptions can contain secret headers or a private URL.
        raise ChannelError(_UNCERTAIN) from None
