"""入口：python -m kdmcp  （stdio MCP 服务）
配置：python -m kdmcp --setup        （网页向导；--setup-cli 为命令行向导，--setup --status 看状态）
自检：python -m kdmcp --selftest   （只读：知识库加载 + 连接配置检查，不打印密钥）
远程：python -m kdmcp --http [--host 127.0.0.1] [--port 8701] [--path /mcp]
      令牌放环境变量 MCP_HTTP_TOKEN，详见 docs/REMOTE.md
"""
import json
import os
import sys

from .config import load_config
from .server import build_server


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--setup" in argv or "--setup-cli" in argv:
        from .setup_hooks import setup_main
        return setup_main(argv)
    cfg = load_config()
    server = build_server(cfg)
    if "--selftest" in argv:
        out = server.selftest(connect="--connect" in argv)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    if "--list-tools" in argv:
        for t in server.registry.visible_tools():
            print(f"{t.name:28s} [{t.tier}] {t.title}")
        return 0
    if "--http" in argv:
        from .mcp_http import http_options
        return server.serve_http(**http_options(argv, os.environ, 8701))
    server.serve_stdio()
    return 0


if __name__ == "__main__":
    sys.exit(main())
