"""Sayori Content Publisher — run with Python 3.10+ on a trusted personal computer."""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

from studio import collect, drafts, speech
from studio.store import Desk, js, check, MEDIA, now, clean_targets
from studio.matrix import read_matrix, save_matrix

ROOT=Path(__file__).resolve().parent
WEB=ROOT/"web"
API_LIMIT=12*1024*1024
VIDEO_LIMIT=128*1024**3

def settings():
    yt_keys={"SAYORI_YOUTUBE_CLIENT_ID","SAYORI_YOUTUBE_CLIENT_SECRET","SAYORI_YOUTUBE_REFRESH_TOKEN"}
    yt_all=yt_keys|{"SAYORI_YOUTUBE_ACCESS_TOKEN"}
    for name in ("local.env","data/youtube.env"):
        path=ROOT/name
        if not path.is_file():continue
        values={}
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            k,sep,v=line.partition("=")
            if sep and re.fullmatch(r"(?:SAYORI_[A-Z0-9_]+|YOUTUBE_API_KEY|GITHUB_USER|YOUTUBE_HANDLE)",k.strip()):
                if v.strip():values[k.strip()]=v.strip()
        if name=="data/youtube.env":
            values={k:v for k,v in values.items() if k in yt_keys}
        if yt_all.intersection(values):
            if yt_all.intersection(os.environ):
                print("有多个 YouTube 授权来源，保留前一组。发送前请只使用一个来源")
                values={k:v for k,v in values.items() if k not in yt_all}
            elif "SAYORI_YOUTUBE_ACCESS_TOKEN" in values and yt_keys.intersection(values):
                raise ValueError("请移除重复的 YouTube 授权")
        for k,v in values.items():os.environ.setdefault(k,v)
    if (ROOT/"tools").is_dir():
        os.environ["PATH"]=str(ROOT/"tools")+os.pathsep+os.environ.get("PATH","")

def expose(j):
    return {k:v for k,v in j.items() if k!="reviews"}

def execute(store,action,d):
    if action=="scan":return {"added":store.scan(force=True)}
    if action=="new":return expose(store.add(d.get("source",{})))
    if action=="import":return {"added":store.import_old(d)}
    if action=="prefs":return store.configure(d)
    if action=="feedback":return store.feedback(d)
    if action=="collect":return store.refresh(d["sources"])
    j=store.get(d["id"])
    check(j["rev"]==d.get("rev"),"这条素材已有更新，请刷新")
    p=d.get("platform")
    if action=="save":return expose(store.save(j,d))
    if action=="generate":
        store.generate(j,d.get("targets"),d.get("ai") is True)
        return expose(store.write(j))
    if action=="speech":
        src=dict(j["source"],sub=speech.transcribe(store.path(j)))
        return expose(store.save(j,{"source":src}))
    if action=="inspect":return expose(store.inspect(j))
    if action=="plan":
        check(j["analysis"],"请先分析视频")
        return drafts.plan(j["source"],j["analysis"]["duration"],use_ai=d.get("ai") is True)
    if action=="proposal":return store.proposal(j,d["plan"])
    if action=="cut":return expose(store.render(j,d["ranges"]))
    if action=="preview":return store.preview(j,p)
    if action=="release":return store.release(j,p,d)
    if action=="manual":return store.confirm_manual(j,p,d["url"])
    if action=="attach":
        other=store.get(d["other"])
        store.path(other)
        check(not j["asset"],"已有视频，请新建源稿后绑定")
        j["asset"]=other["asset"]
        j["reviews"]={}
        return expose(store.write(j))
    raise ValueError("未知操作")

class LocalServer(ThreadingHTTPServer):
    # Finish in-flight writes before process exit.
    daemon_threads=False
    allow_reuse_address=False
    def __init__(self,store,port=0):
        self.store=store
        self.upload_lock=threading.Lock()
        self.render_lock=threading.BoundedSemaphore(1)
        self.token=secrets.token_hex(32)
        super().__init__(("127.0.0.1",port),Handler)
        self.host="127.0.0.1:"+str(self.server_port)
        self.origin="http://"+self.host

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass

    def headers_for(self,kind,length,status=200,filename=None,cookie=False,extra=None):
        self.send_response(status)
        self.send_header("Content-Type",kind)
        self.send_header("Content-Length",str(length))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.send_header("Content-Security-Policy","default-src 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'; form-action 'none'; img-src 'self' data:; media-src 'self' blob:")
        if filename:self.send_header("Content-Disposition",'attachment; filename="'+filename+'"')
        if cookie:self.send_header("Set-Cookie",f"desk{self.server.server_port}={self.server.token}; Path=/; HttpOnly; SameSite=Strict")
        for k,v in (extra or {}).items():self.send_header(k,v)
        self.end_headers()

    def reply(self,data,kind="application/json; charset=utf-8",status=200,filename=None,cookie=False):
        if not isinstance(data,bytes):data=js(data).encode("utf-8")
        self.headers_for(kind,len(data),status,filename,cookie)
        self.wfile.write(data)

    def stream(self,path):
        with path.open("rb") as f:
            size=os.fstat(f.fileno()).st_size
            a,b=0,size-1
            header=self.headers.get("Range")
            extra={"Accept-Ranges":"bytes"}
            if header:
                m=re.fullmatch(r"bytes=(\d*)-(\d*)",header)
                if not m or not any(m.groups()):return self.reply({},status=416)
                if m[1]:
                    a=int(m[1])
                    if m[2]:b=min(int(m[2]),b)
                else:a=max(0,size-int(m[2]))
                if a>b:return self.reply({},status=416)
                extra["Content-Range"]=f"bytes {a}-{b}/{size}"
            kind={".mp4":"video/mp4",".srt":"application/octet-stream",".csv":"text/csv",".jpg":"image/jpeg"}.get(path.suffix.lower(),mimetypes.guess_type(path.name)[0] or "application/octet-stream")
            self.headers_for(kind,b-a+1,206 if header else 200,extra=extra)
            f.seek(a)
            left=b-a+1
            while left>0:
                buf=f.read(min(left,128*1024))
                if not buf:break
                self.wfile.write(buf)
                left-=len(buf)

    def allowed(self,write):
        h=self.headers
        if h.get("Host")!=self.server.host:return False
        if h.get("Origin",self.server.origin)!=self.server.origin:return False
        if h.get("Sec-Fetch-Site","none") not in {"none","same-origin"}:return False
        if write:
            return (h.get("Origin")==self.server.origin and
                    secrets.compare_digest(h.get("X-Desk",""),self.server.token))
        if self.path in ("/","/studio","/matrix/","/app.js","/style.css"):return True
        cookie=f"desk{self.server.server_port}={self.server.token}"
        return cookie in self.headers.get("Cookie","").split("; ")

    def read(self):
        s=self.server.store
        u=urlsplit(self.path).path
        if u=="/api/matrixinbox":
            with s.db() as db:
                jobs=[row[0] for row in db.execute("SELECT id FROM jobs")]
            return self.reply({"jobs":jobs,"history":[t for t in s.history() if t["status"]=="manual"]})
        if u=="/api/matrix":return self.reply(read_matrix(s))
        if u=="/matrix/":
            data=(ROOT/"matrix"/"index.html").read_bytes().replace(b"__SESSION__",self.server.token.encode("ascii"))
            return self.reply(data,"text/html; charset=utf-8",cookie=True)
        if u.startswith("/matrix/"):
            name=u[len("/matrix/"):]
            if name not in {"style.css","brand.svg","icons.js","engine.js","examples.js","art.js","matrix.js","LUCIDE-LICENSE.txt"}:
                return self.reply({},status=404)
            kind={".css":"text/css",".js":"text/javascript",".svg":"image/svg+xml",".txt":"text/plain"}[Path(name).suffix]
            return self.reply((ROOT/"matrix"/name).read_bytes(),kind+"; charset=utf-8")
        if u in ("/","/studio"):
            data=(WEB/"index.html").read_bytes().replace(b"__SESSION__",self.server.token.encode("ascii"))
            return self.reply(data,"text/html; charset=utf-8",cookie=True)
        if u in ("/app.js","/style.css"):
            return self.reply((WEB/u[1:]).read_bytes(),"text/"+("javascript" if u.endswith("js") else "css")+"; charset=utf-8")
        if u=="/api/state":return self.reply(s.snapshot())
        if u=="/api/topics":
            seed=ROOT/"personal"/"topics.json"
            return self.reply(json.loads(seed.read_text(encoding="utf-8")) if seed.is_file() else [])
        if u=="/api/history.csv":return self.reply(s.metrics_csv(),"text/csv",filename="history.csv")
        m=re.fullmatch(r"/(job|bundle|kit|asset|output)/([a-f0-9]{20})(?:/([a-zA-Z0-9][a-zA-Z0-9_.-]{0,120}))?",u)
        if not m:return self.reply({},status=404)
        kind,jid,name=m.groups()
        j=s.get(jid)
        if kind=="job":return self.reply(expose(j))
        if kind=="kit":return self.reply(s.edit_kit(j),"application/zip",filename="edit-"+jid+".zip")
        if kind=="bundle":return self.reply(s.package(j),"application/zip",filename="desk-"+jid+".zip")
        if kind=="asset":return self.stream(s.path(j))
        check(name and name.endswith((".jpg",".csv",".srt",".mp4")),"类型不支持")
        f=s.out(j)/name
        check(f.is_file() and not f.is_symlink() and f.resolve().parent==s.out(j).resolve(),"找不到导出文件")
        return self.stream(f)

    def accept_file(self,s,name,size):
        name=unquote(name)
        check(name and len(name)<=180 and not re.search(r'[\x00-\x1f/\\:*?"<>|]',name) and not name.startswith(".")
              and not (os.path.isreserved(name) if hasattr(os.path,"isreserved") else Path(name).is_reserved()),"请用普通的本地文件名")
        path=s.inbox/name
        check(path.suffix.lower() in MEDIA|{".srt",".txt"},"请选择视频、SRT 字幕或 TXT 文案")
        check(0<size<= (VIDEO_LIMIT if path.suffix.lower() in MEDIA else 2000000),"文件大小不支持")
        with self.server.upload_lock:
            check(not path.exists() and not path.is_symlink(),"已存在同名文件。请直接扫描，或把新版另存为新名字")
            check(shutil.disk_usage(s.inbox).free>size+8_000_000,"本机空间不足，建议直接选择导出目录")
            tmp=None
            try:
                with tempfile.NamedTemporaryFile(dir=s.inbox,prefix=".ingest-",delete=False) as f:
                    tmp=Path(f.name)
                    while size:
                        buf=self.rfile.read(min(size,1024*1024))
                        check(bool(buf),"写入中断")
                        f.write(buf)
                        size-=len(buf)
                # Atomic no-overwrite, even when an export completed during this upload.
                if os.name=="nt":os.rename(tmp,path)
                else:os.link(tmp,path)
            finally:
                if tmp:tmp.unlink(missing_ok=True)
        return {"file":name}

    def post(self):
        s=self.server.store
        n=int(self.headers.get("Content-Length",0))
        check(n>=0 and not self.headers.get("Transfer-Encoding"),"不支持此传输方式")
        if self.path=="/api/file":
            return self.reply(self.accept_file(s,self.headers.get("X-Filename",""),n))
        check(n<=API_LIMIT,"文件太大，请拆分")
        raw=self.rfile.read(n)
        if self.path=="/api/csv":
            items=collect.parse_csv(raw)
            s.ingest(items)
            return self.reply({"count":len(items)})
        m=re.fullmatch("/api/([a-z]+)",self.path)
        check(m and self.headers.get_content_type()=="application/json","需要 JSON")
        d=json.loads(raw)
        check(isinstance(d,dict),"请求格式错误")
        if m[1]=="matrix":return self.reply(save_matrix(s,d))
        if m[1]=="matrixdraft":
            return self.reply(expose(s.add(d["source"],targets=clean_targets(d["targets"]))))
        if m[1] in ("inspect","cut","plan","speech"):
            with self.server.render_lock:res=execute(s,m[1],d)
        else:res=execute(s,m[1],d)
        return self.reply(res)

    def handle_app(self,write):
        self.connection.settimeout(180)
        try:
            if not self.allowed(write):return self.reply({"error":"会话已过期，请刷新"},status=403)
            return self.post() if write else self.read()
        except (BrokenPipeError,ConnectionResetError,TimeoutError):return
        except (ValueError,RuntimeError) as exc:return self.reply({"error":str(exc)[:380]},status=400)
        except (TypeError,KeyError,IndexError,AttributeError,OverflowError):return self.reply({"error":"输入格式有误，请检查后再试"},status=400)
        except (OSError,sqlite3.Error):return self.reply({"error":"本机文件或数据库不可用，请检查路径、权限和空间"},status=500)
        except Exception:return self.reply({"error":"处理未完成。若曾提交，请先核查平台回执"},status=500)

    def do_GET(self):self.handle_app(False)
    def do_POST(self):self.handle_app(True)

def monitor(s,stop):
    while not stop.wait(15):
        try:
            p=s.prefs()
            if p["auto"]:s.scan()
            if p["sources"] and now()-p["last"]>=86400:s.refresh(p["sources"],auto=True)
        except Exception:
            print("自动检查未完成，请尝试手动刷新")

def main():
    settings()
    ap=argparse.ArgumentParser()
    ap.add_argument("--inbox",type=Path)
    ap.add_argument("--no-browser",action="store_true")
    ap.add_argument("--port",type=int,default=0)
    ap.add_argument("--scan",action="store_true",help="本地扫描并退出")
    ap.add_argument("--collect",action="store_true",help="采集已选公开来源并退出")
    opt=ap.parse_args()
    inbox=opt.inbox or os.getenv("SAYORI_INBOX") or ROOT/"inbox"
    s=Desk(ROOT/"data",inbox)
    if opt.scan or opt.collect:
        if opt.scan:print("新素材",len(s.scan()))
        if opt.collect:print(s.refresh(s.prefs()["sources"],auto=True))
        return
    # Optional local examples are never part of API setup or publishing.
    sample=ROOT/"personal"/"baseline.csv"
    if sample.is_file() and not s.recent():
        try:s.ingest(collect.parse_csv(sample.read_bytes()))
        except ValueError:print("历史记录格式不匹配，已跳过")
    s.scan(example=sample.is_file() and s.inbox==ROOT/"inbox")
    server=LocalServer(s,opt.port)
    stop=threading.Event()
    threading.Thread(target=monitor,args=(s,stop),daemon=True).start()
    print("Sayori Studio   "+server.origin+"/matrix/",flush=True)
    print("保持本窗口打开。Ctrl+C 停止，投稿进行中请先等待回执",flush=True)
    if not opt.no_browser:webbrowser.open(server.origin+"/matrix/")
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:stop.set();server.server_close()

if __name__=="__main__":main()
