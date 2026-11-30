"""出口脱敏：工具返回给 AI / 客户端之前，把客户名、人名、真实单号替换成代号。

知识库原文（实施档案）保持不动，映射表只放本机，不进仓库：
  KDMCP_REDACT_FILE   映射表 JSON 路径，默认 ~/.kdmcp/redact.json
  KDMCP_REDACT        追加的简单映射，如 "CUST_A=DEMO;张三=负责人"（字面量，大小写不敏感）

映射表格式（见 redact.example.json）：
  {"rules": [
    {"find": "CUST_A_VN", "replace": "DEMO"},                     字面量，大小写不敏感
    {"find": "cust[_ ]?a", "replace": "DEMO", "regex": true},     正则（Python re，自带 IGNORECASE）
    {"find": "PV-\\d{6}-\\d{6}", "replace": "PV-000001", "regex": true}
  ]}

规则按列出顺序执行，先写长的、具体的。
入参反向还原：工具入参里出现代号（如 org="DEMO"）时，还原成该代号对应的第一条字面量规则的原文，
这样 AI 看到的是 DEMO，查 ERP 时仍用真实组织编码。正则规则不参与还原。
"""
import json
import re
from pathlib import Path


class Redactor:
    def __init__(self, rules=None, source=None, errors=None):
        self.source = source
        self.errors = list(errors or [])
        self._fwd = []      # [(compiled, replace)]
        self._rev = {}      # alias -> original（仅字面量）
        for r in rules or []:
            find, rep = str(r.get("find") or ""), str(r.get("replace") or "")
            if not find:
                continue
            try:
                pat = re.compile(find if r.get("regex") else re.escape(find), re.IGNORECASE)
            except re.error as e:
                self.errors.append(f"正则无效 {find!r}: {e}")
                continue
            self._fwd.append((pat, rep))
            if not r.get("regex") and rep and rep not in self._rev and r.get("restore", True):
                self._rev[rep] = find
        self._rev_pat = (re.compile("|".join(re.escape(a) for a in sorted(self._rev, key=len, reverse=True)))
                         if self._rev else None)

    def __bool__(self):
        return bool(self._fwd)

    # ---- 出口 ----
    def text(self, s):
        for pat, rep in self._fwd:
            s = pat.sub(rep, s)
        return s

    def apply(self, obj):
        """递归脱敏 dict / list / str（含 dict 的键）。"""
        if not self._fwd:
            return obj
        if isinstance(obj, str):
            return self.text(obj)
        if isinstance(obj, dict):
            return {(self.text(k) if isinstance(k, str) else k): self.apply(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [self.apply(v) for v in obj]
        return obj

    # ---- 入口 ----
    def restore(self, obj):
        """把入参里的代号还原成原文（只在本机内部使用，不会回到出口）。"""
        if self._rev_pat is None:
            return obj
        if isinstance(obj, str):
            return self._rev_pat.sub(lambda m: self._rev[m.group(0)], obj)
        if isinstance(obj, dict):
            return {k: self.restore(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.restore(v) for v in obj]
        return obj

    def describe(self):
        """可展示的状态：只给规则数量和来源，不给规则内容。"""
        return {"enabled": bool(self._fwd), "rules": len(self._fwd), "source": self.source,
                "errors": self.errors}


def load_redactor(env, path=None) -> Redactor:
    rules, errors, sources = [], [], []
    pp = Path(path) if path else None
    if pp and pp.exists():
        try:
            rules += json.loads(pp.read_text(encoding="utf-8")).get("rules", [])
            sources.append(str(pp))
        except Exception as e:
            errors.append(f"映射表读取失败 {pp}: {type(e).__name__}")
    for pair in (env.get("KDMCP_REDACT") or "").split(";"):
        if "=" in pair:
            f, r = pair.split("=", 1)
            if f.strip():
                rules.append({"find": f.strip(), "replace": r.strip()})
                if "KDMCP_REDACT" not in sources:
                    sources.append("KDMCP_REDACT")
    return Redactor(rules, ", ".join(sources) or None, errors)
