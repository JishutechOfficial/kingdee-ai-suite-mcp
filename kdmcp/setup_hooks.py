"""接入共享配置向导（jishu_setup）：共享配置 ↔ 环境变量形式的配置、连接测试、打开向导。

共享配置里金蝶的键就是环境变量名（KDMCP_*），所以这里只做类型转换：
  列表 → 逗号分隔；开关 → "1" / "0"；密钥从系统凭据管理器取。
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import jishu_setup  # noqa: E402
from jishu_setup import spec, store, web  # noqa: E402

PRODUCT = "kingdee"
KEYS = [f["k"] for f in spec.fields(PRODUCT)]


def _placeholder(v):
    """模板里的占位符（如 <host>）当作没填。"""
    return isinstance(v, str) and "<" in v and ">" in v


def to_env(values):
    out = {}
    for f in spec.fields(PRODUCT):
        v = values.get(f["k"])
        if spec.empty(v):
            continue
        if f["t"] == "tag":
            v = ",".join(v) if isinstance(v, list) else str(v)
        elif f["t"] == "switch":
            v = "1" if (v is True or str(v).strip().lower() in ("1", "true", "yes", "on")) else "0"
        out[f["k"]] = str(v)
    return out


def env_overrides(environ=None):
    environ = os.environ if environ is None else environ
    return {k: environ[k] for k in KEYS if environ.get(k) and not _placeholder(environ[k])}


def merged_env(environ=None):
    """共享配置打底，进程环境变量覆盖（非空、非占位符才算）。"""
    environ = dict(os.environ if environ is None else environ)
    vals, _ = store.resolved(PRODUCT)
    out = to_env(vals)
    for k, v in environ.items():
        if k in KEYS and (not v or _placeholder(v)):
            continue
        out[k] = v
    return out


def fingerprint():
    return store.fingerprint()


def _tester(values):
    from .adapters import AdapterError, create_adapter
    env = to_env(values)
    try:
        ad = create_adapter((env.get("KDMCP_PRODUCT") or "aisuite").lower(), env)
        r = ad.ping()
    except AdapterError as e:
        return {"ok": False, "summary": str(e), "detail": e.hint or ""}
    ok = bool(r.get("ok", True)) if isinstance(r, dict) else True
    return {"ok": ok, "summary": "已拿到访问令牌" if ok else "认证失败",
            "detail": "" if ok else str(r)[:300]}


def register():
    web.register(PRODUCT, tester=_tester, env_reader=env_overrides)


def open_wizard(open_page=True):
    register()
    info = web.start(PRODUCT, open_page=open_page)
    st = store.status(PRODUCT, env=env_overrides())
    return {
        "ok": True,
        "url": info["url"],
        "browser_opened": info["opened"],
        "status": st,
        "tell_user": ("已在浏览器打开配置页面。" if info["opened"] else "请在浏览器打开上面的链接。")
                     + "请用户本人在页面里填写并保存（密钥只存进本机凭据管理器）；保存后下一次调用工具即生效，不用重启。"
                     + "不要让用户把密钥发到对话里。",
    }


def setup_main(argv):
    register()
    from jishu_setup import cli
    args = [a for a in argv if a not in ("--setup", "--setup-cli")]
    if "--setup-cli" in argv:
        args.append("--cli")
    return cli.main(args, default_product=PRODUCT)


__all__ = ["jishu_setup", "to_env", "merged_env", "env_overrides", "fingerprint", "open_wizard", "setup_main"]
