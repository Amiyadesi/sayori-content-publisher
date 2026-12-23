"""Local-only matrix persistence. Never trigger a network operation from a matrix write."""
import json
import os
import tempfile
from pathlib import Path

from .store import check, js


def read_matrix(store):
    path = store.home / "matrix.json"
    if not path.exists():
        seed = store.home.parent / "personal" / "matrix-seed.json"
        if seed.is_file() and not seed.is_symlink():
            return {"rev": 0, "data": json.loads(seed.read_text(encoding="utf-8-sig"))}
        return {"rev": 0, "data": None}
    check(not path.is_symlink(), "不支持数据文件链接")
    return json.loads(path.read_text(encoding="utf-8"))


def save_matrix(store, request):
    data = request.get("data")
    check(isinstance(data, dict) and data.get("format") == "sayori.matrix.1"
          and isinstance(data.get("projects"), list) and isinstance(data.get("pins"), list)
          and isinstance(data.get("series"), list) and isinstance(data.get("samples"), bool),
          "矩阵备份格式不正确")
    check(len(js(data).encode()) <= 5_000_000, "请只保存素材路径")
    # Serialize across separate launches too, then atomically replace within one filesystem.
    with store.db() as db:
        db.execute("BEGIN IMMEDIATE")
        state = read_matrix(store)
        check(state["rev"] == request.get("rev"), "其他窗口已更新，刷新后再保存")
        new_rev = state["rev"] + 1
        dest = store.home / "matrix.json"
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(dir=store.home, delete=False) as f:
                tmp = Path(f.name)
                f.write(js({"rev": new_rev, "data": data}).encode())
                f.flush()
                os.fsync(f.fileno())
            if dest.is_file():
                old = store.home / "matrix.previous.json"
                check(not old.is_symlink(), "备份文件无效")
                old.write_bytes(dest.read_bytes())
            os.replace(tmp, dest)
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)
    return {"rev": new_rev}

