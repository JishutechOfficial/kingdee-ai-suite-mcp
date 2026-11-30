"""调用日志（JSONL，本机）。自动去掉密钥类字段。"""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

SECRET_KEYS = ("secret", "password", "token", "pwd", "appsecuret", "client_secret")


def redact(o):
    if isinstance(o, dict):
        return {k: ("***" if any(s in k.lower() for s in SECRET_KEYS) else redact(v)) for k, v in o.items()}
    if isinstance(o, list):
        return [redact(x) for x in o]
    return o


class AuditLog:
    def __init__(self, log_dir: Path):
        self.dir = Path(log_dir)
        self.ok = True
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
        except Exception:
            self.ok = False

    def write(self, tool, args, tier, outcome, ms, extra=None):
        if not self.ok:
            return
        rec = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "tool": tool,
               "tier": tier, "outcome": outcome, "ms": ms, "args": redact(args)}
        if extra:
            rec.update(redact(extra))
        try:
            f = self.dir / f"kdmcp-{datetime.now().strftime('%Y%m%d')}.jsonl"
            with f.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception:
            pass


class Timer:
    def __enter__(self):
        self.t = time.time()
        return self

    def __exit__(self, *a):
        self.ms = int((time.time() - self.t) * 1000)
