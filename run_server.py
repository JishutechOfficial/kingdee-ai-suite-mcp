"""MCP 客户端启动入口：python <本文件的完整路径>
不依赖当前目录，Claude Desktop / Claude Code / Cursor 都用这一行。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kdmcp.__main__ import main  # noqa: E402

sys.exit(main())
