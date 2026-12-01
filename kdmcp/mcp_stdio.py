"""最小 MCP stdio 实现（JSON-RPC 2.0，按行分隔），只依赖标准库。

支持：initialize / notifications/initialized / ping / tools/list / tools/call。
选择不依赖 mcp SDK：和交付原型一样纯标准库，Windows 上零安装可跑。
"""
import io
import json
import sys
import traceback

SUPPORTED_PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"]


class StdioServer:
    def __init__(self, name, version, instructions, registry, log=None, outbound=None):
        self.outbound = outbound  # 出口过滤（脱敏），作用于每一条发出的消息
        self.name = name
        self.version = version
        self.instructions = instructions
        self.registry = registry
        self.log = log

    # ---- transport ----
    def serve_stdio(self, stdin=None, stdout=None):
        stdin = stdin or io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8")
        stdout = stdout or io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", newline="\n")
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                self._write(stdout, {"jsonrpc": "2.0", "id": None,
                                     "error": {"code": -32700, "message": "Parse error"}})
                continue
            batch = msg if isinstance(msg, list) else [msg]
            replies = [r for r in (self.handle(m) for m in batch) if r is not None]
            for r in replies:
                self._write(stdout, self.outbound(r) if self.outbound else r)

    def serve_http(self, **opts):
        """Streamable HTTP 方式提供服务（见 mcp_http.py）。消息处理和出口脱敏与 stdio 完全相同。"""
        from .mcp_http import serve_http

        def serialize(r):
            return json.dumps(self.outbound(r) if self.outbound else r, ensure_ascii=False)
        return serve_http(self.handle, serialize, name=self.name, **opts)

    @staticmethod
    def _write(stdout, obj):
        stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
        stdout.flush()

    # ---- dispatch ----
    def handle(self, msg):
        mid = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}
        is_notification = "id" not in msg
        try:
            if method == "initialize":
                want = params.get("protocolVersion")
                ver = want if want in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0]
                result = {
                    "protocolVersion": ver,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": self.name, "version": self.version},
                    "instructions": self.instructions,
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": [t.to_mcp() for t in self.registry.visible_tools()]}
            elif method == "tools/call":
                result = self.registry.call(params.get("name"), params.get("arguments") or {})
            elif method and method.startswith("notifications/"):
                return None
            else:
                if is_notification:
                    return None
                return {"jsonrpc": "2.0", "id": mid,
                        "error": {"code": -32601, "message": f"Method not found: {method}"}}
        except Exception as e:  # 不让服务因单个请求崩溃
            if is_notification:
                return None
            sys.stderr.write(traceback.format_exc())
            return {"jsonrpc": "2.0", "id": mid,
                    "error": {"code": -32603, "message": f"Internal error: {e}"}}
        if is_notification:
            return None
        return {"jsonrpc": "2.0", "id": mid, "result": result}
