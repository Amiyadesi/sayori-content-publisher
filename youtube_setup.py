"""Optional local YouTube authorization, run with a Google Desktop client JSON.

An authorization grant never uploads a video. The API client reads credentials
from data/youtube.env only when the user starts/restarts the studio.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit
import webbrowser

from studio import channels

SCOPE = "https://www.googleapis.com/auth/youtube.upload"
OUTPUT = Path(__file__).resolve().parent / "data" / "youtube.env"


class SetupError(Exception):
    pass


def _safe(value) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.~/+=-]+", value) is not None


def _client(path: Path):
    if not path.is_file() or path.stat().st_size > 128 * 1024:
        raise SetupError("请选择 Google 下载的桌面应用 OAuth JSON")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    client = data.get("installed") if isinstance(data, dict) else None
    if not isinstance(client, dict):
        raise SetupError("需要桌面应用 OAuth 客户端，不支持 Web 或服务账号")
    cid, secret = client.get("client_id"), client.get("client_secret")
    if not (_safe(cid) and cid.endswith(".apps.googleusercontent.com") and _safe(secret)):
        raise SetupError("桌面应用的客户端 ID 或密钥格式不正确")
    # Never use token_uri, auth_uri or redirect URIs supplied by an input file.
    return cid, secret


def _wait_for_code(cid, verifier, timeout=300):
    state = secrets.token_urlsafe(32)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    result = {}

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # The query string is a one-time credential.

        def answer(self, status, body):
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'")
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))

        def do_GET(self):
            try:
                target = urlsplit(self.path)
                args = parse_qs(target.query, keep_blank_values=True, max_num_fields=25)
                valid = (self.headers.get("Host") == host and target.path == "/"
                         and not target.netloc and not target.scheme
                         and len(args.get("state", [])) == 1
                         and secrets.compare_digest(args["state"][0], state))
            except (ValueError, TypeError):
                valid = False
            if not valid:
                return self.answer(400, "无效的回调，请回到 Google 授权页面")
            codes = args.get("code", [])
            if "error" in args or len(codes) != 1 or not codes[0]:
                result["denied"] = True
                return self.answer(400, "授权未完成，未保存新凭证")
            result["code"] = codes[0]
            self.answer(200, "授权码已送回本机。请关闭此页，在终端确认授权结果")

    class Loopback(HTTPServer):
        def get_request(self):
            sock, addr = super().get_request()
            sock.settimeout(3)
            return sock, addr

        def handle_error(self, request, client_address):
            # A closed browser or malformed request must not log the callback.
            pass

    with Loopback(("127.0.0.1", 0), Callback) as server:
        host = f"127.0.0.1:{server.server_port}"
        redirect = f"http://{host}/"
        auth_url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
            "client_id": cid, "redirect_uri": redirect, "response_type": "code",
            "scope": SCOPE, "access_type": "offline", "prompt": "select_account consent",
            "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
        })
        if not webbrowser.open(auth_url):
            raise SetupError("无法打开系统浏览器，请在带浏览器的本机运行")
        server.timeout = 1
        deadline = time.monotonic() + timeout
        while not result and time.monotonic() < deadline:
            server.handle_request()
        if "code" not in result:
            raise SetupError("授权取消或超时，没有保存新凭证")
        return result["code"], redirect


def _store(dest: Path, content: str, replace: bool):
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if dest.parent.is_symlink() or dest.is_symlink():
        raise SetupError("不向符号链接写入授权信息")
    if not replace:
        fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
        return
    fd, name = tempfile.mkstemp(dir=dest.parent, prefix=".oauth-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
        os.replace(name, dest)
    finally:
        Path(name).unlink(missing_ok=True)


def authorize(path: Path, dest: Path, replace: bool = False):
    if dest.exists() and not replace:
        raise SetupError("已有授权文件。确认更换频道或重新授权时再加 --replace")
    cid, secret = _client(path)
    verifier = secrets.token_urlsafe(64)
    code, redirect = _wait_for_code(cid, verifier)
    body = urlencode({
        "client_id": cid, "client_secret": secret, "code": code, "code_verifier": verifier,
        "grant_type": "authorization_code", "redirect_uri": redirect,
    }).encode("ascii")
    response = channels._request("oauth2.googleapis.com", "/token", body,
                                 content_type="application/x-www-form-urlencoded")[1]
    refresh = response.get("refresh_token")
    if not _safe(refresh) or SCOPE not in response.get("scope", SCOPE).split():
        raise SetupError("未获得有效的离线上传授权，未保存新凭证")
    _store(dest, f"SAYORI_YOUTUBE_CLIENT_ID={cid}\n"
                 f"SAYORI_YOUTUBE_CLIENT_SECRET={secret}\n"
                 f"SAYORI_YOUTUBE_REFRESH_TOKEN={refresh}\n", replace)


def main():
    parser = argparse.ArgumentParser(description="通过本机浏览器授权 YouTube 视频上传")
    parser.add_argument("client", nargs="?", help="Google 桌面应用 OAuth 客户端 JSON")
    parser.add_argument("--replace", action="store_true", help="授权成功后替换旧的本地配置")
    args = parser.parse_args()
    try:
        name = args.client or input("请拖入桌面应用 JSON，再按回车\n").strip().strip("\"'")
        print("即将打开 Google，仅申请上传权限。核对目标频道，完成后回到这里")
        authorize(Path(name).expanduser(), OUTPUT, args.replace)
    except SetupError as exc:
        print(str(exc))
        return 1
    except (KeyboardInterrupt, Exception):
        print("授权未完成，请检查桌面客户端文件、授权配置和本机连接")
        return 1
    print("授权已写入 data/youtube.env，请重启工作台。本次没有上传视频")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
