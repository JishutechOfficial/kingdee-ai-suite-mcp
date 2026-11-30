"""入口：python -m kdmcp  （stdio MCP 服务）
自检：python -m kdmcp --selftest   （只读：知识库加载 + 连接配置检查，不打印密钥）
"""
import json
import sys

from .config import load_config
from .server import build_server


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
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
    server.serve_stdio()
    return 0


if __name__ == "__main__":
    sys.exit(main())
