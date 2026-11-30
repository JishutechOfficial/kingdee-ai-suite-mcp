"""环境自检（不连 ERP 登录，不打印密钥）。用法：python scripts/doctor.py
检查：Python 版本、知识库、环境变量是否齐、组织范围、写开关、日志目录、ERP 地址能否连通（只测 TCP）、MCP 协议自测。"""
import io
import json
import socket
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

OK, WARN, BAD = "✅", "⚠️ ", "❌"
problems = 0


def line(mark, text, fix=None):
    global problems
    if mark == BAD:
        problems += 1
    print(f"{mark} {text}")
    if fix:
        print(f"     → {fix}")


def main():
    print("== Kingdee AI Suite MCP 环境自检 ==\n")
    v = sys.version_info
    line(OK if v >= (3, 10) else BAD, f"Python {v.major}.{v.minor}.{v.micro}",
         None if v >= (3, 10) else "需要 Python 3.10 以上")
    if v < (3, 10):
        return 1

    from kdmcp import __version__
    from kdmcp.config import load_config
    from kdmcp.server import App, build_server
    cfg = load_config()
    print(f"   kdmcp 版本 {__version__}，产品线 {cfg.product}\n")

    # 知识库
    app = App(cfg)
    st = app.knowledge.stats()
    if cfg.knowledge_root and st["nodes"] and st["pits"]:
        line(OK, f"知识库：{cfg.knowledge_root}（节点 {st['nodes']}，PIT {st['pits']}，族 {st['families']}）")
    else:
        line(BAD, f"知识库没加载：{'; '.join(st['load_errors']) or cfg.knowledge_root}",
             "设置 KDMCP_KNOWLEDGE_ROOT 指向「00 AI交付管理系统」文件夹")

    # ERP 配置
    print()
    if not app.adapter:
        line(BAD, f"适配器加载失败：{app.adapter_error}")
    else:
        d = app.adapter.describe()
        miss = d.get("missing_settings") or []
        if miss:
            line(WARN, "ERP 连接变量未齐（只影响 ERP 回读工具，知识工具照常可用）：" + ", ".join(miss),
                 "运行 scripts\\set_env.ps1 交互设置，或在 MCP 客户端 env 段配置")
        else:
            line(OK, f"ERP 连接变量齐全：{d['base_url']}，认证 {d['auth_mode']}，账号 {d['username']}（密钥已设置，不显示）")
        if d.get("base_url"):
            u = urlparse(d["base_url"])
            port = u.port or (443 if u.scheme == "https" else 80)
            try:
                with socket.create_connection((u.hostname, port), timeout=5):
                    line(OK, f"网络可达：{u.hostname}:{port}")
            except OSError as e:
                line(BAD, f"连不上 {u.hostname}:{port}（{e}）", "检查 VPN / 防火墙 / 地址端口")
    if cfg.allowed_orgs:
        line(OK, f"允许组织：{', '.join(cfg.allowed_orgs)}")
    else:
        line(WARN, "KDMCP_ALLOWED_ORGS 未设置：ERP 工具会拒绝一切调用", "设置为 DEMO")
    line(OK if not cfg.enable_write else WARN,
         "写工具：关闭（只读）" if not cfg.enable_write else f"写工具：已开启，最高等级 {cfg.max_risk}")

    # 日志目录
    try:
        Path(cfg.log_dir).mkdir(parents=True, exist_ok=True)
        t = Path(cfg.log_dir) / ".write_test"
        t.write_text("ok", encoding="utf-8")
        t.unlink()
        line(OK, f"日志目录可写：{cfg.log_dir}")
    except Exception as e:
        line(BAD, f"日志目录不可写：{cfg.log_dir}（{e}）", "设置 KDMCP_LOG_DIR")

    # 协议自测
    srv = build_server(cfg)
    inp = io.StringIO("\n".join(json.dumps(m) for m in [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "kd_pit_match", "arguments": {"error_text": "获取单据的可用模板为空"}}},
    ]) + "\n")
    out = io.StringIO()
    srv.serve_stdio(inp, out)
    rs = [json.loads(x) for x in out.getvalue().splitlines()]
    n = len(rs[1]["result"]["tools"]) if len(rs) > 1 else 0
    hit = json.loads(rs[2]["result"]["content"][0]["text"])["pit_matches"] if len(rs) > 2 else []
    line(OK if n else BAD, f"MCP 协议自测：{n} 个工具可见；样例报错匹配到 {hit[0]['pit_id'] if hit else '无'}")

    print()
    run = ROOT / "run_server.py"
    print("MCP 客户端配置用这一行启动：")
    print(f'   command: "{sys.executable}"')
    print(f'   args:    ["{run}"]')
    print()
    print("结论：" + ("可以使用" if problems == 0 else f"有 {problems} 项必须先修"))
    return 0 if problems == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
