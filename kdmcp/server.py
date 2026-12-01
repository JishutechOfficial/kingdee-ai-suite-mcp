"""工具注册与实现。通用工具层只通过 ProductAdapter 接口访问 ERP。"""
import json
from dataclasses import dataclass
from pathlib import Path

from . import __version__
from .adapters import AdapterError, NotConfigured, create_adapter, list_products
from .core import risk
from .core.assertions import evaluate
from .core.audit import AuditLog, Timer
from .core.guard import OrgGuard
from .core.knowledge import Knowledge
from .core.redact import load_redactor
from .mcp_stdio import StdioServer
from . import setup_hooks
from .config import load_config

PKG_DIR = Path(__file__).resolve().parent.parent

INSTRUCTIONS = """金蝶AI套件 MCP（当前产品线见 kd_status）。用法纪律：
0. 没配置或报「缺少配置」时调用 kd_setup：它在用户浏览器里打开本机配置页，由用户本人填写并保存，保存后立即生效、不用重启。不要向用户索要密钥，也不要让用户把密钥发到对话里。
1. 开工先 kd_status：看产品线、允许组织、写开关、知识库是否加载。
2. 做某个实施节点前先 kd_preflight：看依赖、是否不可逆、挂接 PIT 的判定规则（当提交前检查清单），需要原文时 kd_sop_read。
3. 任何报错原文先 kd_pit_match：高置信命中就照 next_step 做并写明 PIT 编号；没命中再分析，并用 kd_pit_draft 起草 PIT 草稿（必须填 error_signature / next_step）。
4. 每个单据步骤按三段式：动作 → 期望状态 → 回读判据（kd_plan_steps）。保存≠完成，必须回读到期望状态。
5. ERP 只读工具只会查 KDMCP_ALLOWED_ORGS 内的组织；写工具默认关闭；高风险操作（删除、结束初始化、结账/反结账、改预置模板、核算范围、跨组织）MCP 永远不执行，先 kd_risk_classify 再找 负责人 确认。
6. 失败即停：链式操作返回 halted_at 后从卡住的那步续接，不要从头重做，不要机械重试。"""


@dataclass
class Tool:
    name: str
    title: str
    description: str
    schema: dict
    tier: str
    handler: object
    group: str = "knowledge"

    def to_mcp(self):
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "inputSchema": self.schema,
            "annotations": {
                "title": self.title,
                "readOnlyHint": self.tier == "read_only",
                "destructiveHint": self.tier in ("medium", "high"),
                "idempotentHint": self.tier == "read_only",
                "openWorldHint": self.group == "erp",
            },
        }


def _obj(props=None, required=None):
    return {"type": "object", "properties": props or {}, "required": required or [],
            "additionalProperties": False}


S = lambda d, **kw: {"type": "string", "description": d, **kw}
I = lambda d, **kw: {"type": "integer", "description": d, **kw}


class ToolRegistry:
    def __init__(self, app):
        self.app = app
        self.tools = {}

    def add(self, tool):
        self.tools[tool.name] = tool

    def visible_tools(self):
        return [t for t in self.tools.values() if t.group != "write" or self.app.cfg.enable_write]

    def call(self, name, args):
        self.app.reload_if_changed()
        tool = self.tools.get(name)
        if not tool:
            return self.app.redactor.apply(_result({"error": f"未知工具 {name}"}, True))
        with Timer() as tm:
            try:
                out = tool.handler(**self.app.redactor.restore(args))
                is_err = isinstance(out, dict) and bool(out.get("error")) and not out.get("ok")
            except TypeError as e:
                props = list((tool.schema.get("properties") or {}).keys())
                out, is_err = {"error": f"参数错误：{e}", "expected_params": props,
                               "required": tool.schema.get("required")}, True
            except AdapterError as e:
                out, is_err = self.app.explain_error(e), True
            except Exception as e:  # 兜底：返回可读错误，不让客户端看到堆栈
                out, is_err = {"error": f"{type(e).__name__}: {e}",
                               "how_to_fix": "如反复出现，把这条错误和调用参数发给维护者"}, True
        self.app.audit.write(name, args, tool.tier, "error" if is_err else "ok", tm.ms)
        return _result(self.app.redactor.apply(out), is_err)


def _result(obj, is_error=False):
    return {"content": [{"type": "text", "text": json.dumps(obj, ensure_ascii=False, indent=1, default=str)}],
            "isError": bool(is_error)}


class App:
    def __init__(self, cfg):
        self.cfg = cfg
        self.redactor = load_redactor(cfg.env, cfg.redact_file)
        self.knowledge = Knowledge(cfg.knowledge_root, cfg.map_json)
        self.audit = AuditLog(cfg.log_dir)
        self._apply(cfg)
        self.checks = self._load_checks()
        self.registry = ToolRegistry(self)
        self._register()

    def _apply(self, cfg):
        """按配置建立组织边界与适配器（启动时、配置向导保存后各调一次）。"""
        self.cfg = cfg
        self.guard = OrgGuard(cfg.allowed_orgs)
        try:
            self.adapter = create_adapter(cfg.product, cfg.env)
            self.adapter_error = None
        except AdapterError as e:
            self.adapter, self.adapter_error = None, str(e)
        self._fp = setup_hooks.fingerprint() if cfg.from_os else None

    def reload_if_changed(self):
        """配置向导保存后，下一次调用工具时自动生效，不用重启 MCP 客户端。"""
        if not self.cfg.from_os or setup_hooks.fingerprint() == self._fp:
            return False
        new = load_config()
        if (new.knowledge_root, new.map_json) != (self.cfg.knowledge_root, self.cfg.map_json):
            self.knowledge = Knowledge(new.knowledge_root, new.map_json)
        self._apply(new)
        return True

    # ---------- 公共 ----------
    def _load_checks(self):
        items = []
        for p in [PKG_DIR / "data" / "checks.json", self.cfg.env.get("KDMCP_CHECKS_FILE")]:
            if p and Path(p).exists():
                try:
                    items += json.loads(Path(p).read_text(encoding="utf-8")).get("checks", [])
                except Exception:
                    pass
        return items

    def explain_error(self, e: AdapterError):
        out = e.to_dict()
        if isinstance(e, NotConfigured):
            msg = str(e)
            out["how_to_fix"] = ("调用 kd_setup 打开配置向导，请用户本人填写并保存（保存后立即生效，不用重启）。"
                                 "不要让用户把密钥发到对话里。")
            out["setup"] = setup_hooks.store.status("kingdee", env=setup_hooks.env_overrides())
        raw = " ".join(str(x) for x in (e.raw, str(e)) if x)
        out["pit_matches"] = self.knowledge.match_error(raw, top=3)
        return out

    def _need_adapter(self):
        if not self.adapter:
            raise NotConfigured(self.adapter_error or "适配器未加载")
        msg = self.guard.require_configured()
        if msg:
            raise NotConfigured(msg)

    def _form(self, key):
        f = self.adapter.find_form(key)
        if not f:
            raise AdapterError(f"表单目录里没有「{key}」，用 kd_form_catalog 查看；"
                               f"可在 KDMCP_AISUITE_FORMS_FILE 里补充")
        return f

    def _org(self, org):
        o = self.guard.resolve_org(org)
        if not o:
            raise AdapterError(f"组织 {org or '(未指定)'} 不在允许范围 {self.guard.allowed}；"
                               f"跨组织调用属于高风险，MCP 不执行")
        return o

    def _scoped_query(self, form, org, filter="", fields="", page_no=1, page_size=20, data=None):
        flt, scoped = self.guard.scoped_filter(form, org, filter)
        res = self.adapter.query(form, filter=flt, fields=fields, page_no=page_no,
                                 page_size=page_size, data=data)
        rows, dropped, unverifiable = self.guard.filter_rows(form, res.rows)
        warn = []
        if dropped:
            warn.append(f"丢弃了 {dropped} 行其他组织数据（组织过滤条件可能没生效，请修正表单目录 org_filter）")
        if unverifiable and not scoped:
            warn.append(f"{unverifiable} 行无法确认组织（结果里没有组织字段，且表单没有 org_filter）")
        return rows, res, warn

    # ---------- 注册 ----------
    def _register(self):
        r = self.registry.add
        k = self.knowledge
        # 系统
        r(Tool("kd_setup", "打开配置向导",
               "在用户电脑的浏览器里打开本机配置页（只监听 127.0.0.1，一次性链接），由用户本人填写金蝶地址、认证信息、允许的组织等。"
               "密钥存进系统凭据管理器；配置所有 AI 客户端共用，填一次即可；保存后下一次调用工具即生效。"
               "没配置、缺配置、或用户想修改连接时调用。返回链接，浏览器没自动打开时把链接给用户。",
               _obj(), "read_only", self.t_setup, "system"))
        r(Tool("kd_status", "状态与配置", "产品线、允许组织、写开关、知识库加载情况、适配器连接配置（不含密钥）。开工先调。",
               _obj(), "read_only", self.t_status, "system"))
        # 知识层（离线，产品线无关）
        r(Tool("kd_map_overview", "实施地图总览", "9 个阶段、全部节点和 DEMO 状态。",
               _obj(), "read_only", lambda: {"stats": k.stats(), "stages": k.stages()}))
        r(Tool("kd_map_node", "实施节点详情", "节点完整数据：动作、完成判据、依赖、是否不可逆、挂接 PIT 摘要、三段式写法。开工前检查请用 kd_preflight。",
               _obj({"code": S("节点 code，如 FIN.VOUCHER.RULES；也可写中文名片段")}, ["code"]),
               "read_only", lambda code: k.node(code)))
        r(Tool("kd_map_next", "可开工节点", "给出已完成节点，返回依赖已满足、可以开工的节点。",
               _obj({"done_codes": {"type": "array", "items": {"type": "string"}, "description": "已完成的节点 code"}}),
               "read_only", lambda done_codes=None: {"ready": k.next_nodes(done_codes or [])}))
        r(Tool("kd_preflight", "节点开工前检查",
               "做某个实施节点之前调用：依赖节点、是否不可逆（⛔ 需 负责人 确认）、挂接 PIT 的判定规则、族规则、SOP 章节位置、风险等级。"
               "把返回的 pit_rules 当提交前检查清单逐条核对。",
               _obj({"code": S("节点 code（如 INIT.COSTING）或中文名片段")}, ["code"]),
               "read_only", lambda code: k.preflight(code, lambda t: risk.classify("", t))))
        r(Tool("kd_map_chain", "业务链节点", "按业务链列节点：purchase 采购 / sales 销售 / inventory 库存 / production 生产 / finance 财务核算 / common 通用。",
               _obj({"chain": S("链 id 或中文名，如 purchase 或 采购")}, ["chain"]),
               "read_only", lambda chain: k.chain(chain)))
        r(Tool("kd_sop_read", "读 SOP 章节",
               "按地图里的 SOP 引用读原文章节，如「07 §10.4」「07 步骤5.1」「08 §6」「11 §2」。07=新组织初始化 SOP，08=初始化配置全景清单，11=客户交接文档。",
               _obj({"ref": S("SOP 引用"), "max_chars": I("最多返回字符数，默认 6000")}, ["ref"]),
               "read_only", lambda ref, max_chars=6000: k.sop_read(ref, max_chars)))
        r(Tool("kd_pit_list", "按条件列 PIT", "按状态（verified/unverified/untagged/pending_decision）、族（如 F-TPL）、节点 code、关键词筛选 PIT。",
               _obj({"status": S("PIT 状态（可选）"), "family": S("族编号（可选）"), "node": S("节点 code（可选）"),
                     "keyword": S("关键词（可选）"), "limit": I("最多条数，默认 50")}),
               "read_only", lambda status=None, family=None, node=None, keyword=None, limit=50:
               k.pit_list(status, family, node, keyword, limit)))
        r(Tool("kd_pit_get", "读取 PIT", "按编号读一条踩坑记录全文（如 PIT-072 或 72）。",
               _obj({"pit_id": S("PIT 编号")}, ["pit_id"]), "read_only", lambda pit_id: k.pit(pit_id)))
        r(Tool("kd_pit_match", "报错匹配 PIT", "报错原文 → 产品级报错签名 + PIT 库匹配，返回命中 PIT、置信度和下一步。遇到任何报错先调它。",
               _obj({"error_text": S("报错原文或界面现象"), "top": I("返回条数，默认 5")}, ["error_text"]),
               "read_only", self.t_pit_match))
        r(Tool("kd_family_get", "PIT 同根因族", "读一个族（如 F-TPL）的通用规则和包含的 PIT。",
               _obj({"family_id": S("族编号，如 F-TPL")}, ["family_id"]), "read_only", lambda family_id: k.family(family_id)))
        r(Tool("kd_search", "检索交付知识", "在 SOP、实施地图、PIT 里全文检索（空格分隔多个词，全部命中才返回）。",
               _obj({"query": S("检索词"), "scope": S("all|sop|pit|map", enum=["all", "sop", "pit", "map"]),
                     "top": I("返回条数，默认 8")}, ["query"]),
               "read_only", lambda query, scope="all", top=8: {"results": k.search(query, scope, top)}))
        r(Tool("kd_risk_classify", "风险分级", "按高风险操作清单给操作定级（read_only/low/medium/high）和处理方式。",
               _obj({"op": S("操作，如 save/submit/audit/unaudit/delete/endinit"),
                     "description": S("中文描述，如「从 TOAV0050 去掉本组织账簿」"),
                     "amount": {"type": "number", "description": "单据金额（可选）"},
                     "org": S("目标组织（可选）")}),
               "read_only", self.t_risk))
        r(Tool("kd_plan_steps", "三段式步骤", "把单据操作链写成「动作 → 期望状态 → 回读判据」，用于浏览器执行或 SOP。",
               _obj({"form": S("表单 form_id 或中文名"), "ops": {"type": "array", "items": {"type": "string"},
                     "description": "默认 [save, submit, audit]"}, "number": S("单号（可选）")}, ["form"]),
               "read_only", self.t_plan))
        r(Tool("kd_pit_draft", "失败 → PIT 草稿",
               "执行失败且 kd_pit_match 没有高置信命中时，把报错整理成 PIT 草稿（写到草稿目录，不改正式库），由审核线合并编号。",
               _obj({"title": S("一句话标题：现象 + 根因猜测"), "error_text": S("报错原文（必填，作为 error_signature 来源）"),
                     "context": S("在做什么：节点、单据、单号、步骤"), "halted_at": S("卡在哪一步（可选）"),
                     "suspected_cause": S("根因猜测（可选）"), "next_step": S("建议下一步（必填，一句话）"),
                     "map_nodes": {"type": "array", "items": {"type": "string"}, "description": "挂接节点 code"},
                     "org": S("组织（可选）"), "force": {"type": "boolean", "description": "已有高置信命中仍要起草时 true"}},
                    ["title", "error_text", "next_step"]),
               "low", self.t_pit_draft))
        r(Tool("kd_usage_stats", "调用统计", "汇总本机调用日志：各工具调用次数、失败次数、失败率，用来决定先修什么。",
               _obj({"days": I("统计最近几天，默认 30")}), "read_only", self.t_usage_stats, "system"))
        # ERP 只读
        r(Tool("kd_form_catalog", "表单目录", "当前产品线可查询的表单：form_id、中文名、URL 段、组织过滤、是否已实测。",
               _obj({"keyword": S("过滤词（可选）")}), "read_only", self.t_catalog, "erp"))
        r(Tool("kd_ping", "测试连接", "用环境变量里的凭据取一次令牌（不返回令牌）。认证失败后本进程会暂停 10 分钟，防止密钥错误锁定。",
               _obj(), "read_only", self.t_ping, "erp"))
        r(Tool("kd_query", "查询单据/资料", "只读查询，自动加允许组织过滤，并二次过滤结果行。",
               _obj({"form": S("form_id 或中文名"), "filter": S("过滤条件，如 billno like 'PO%'（不用写组织）"),
                     "fields": S("返回字段，逗号分隔（可选）"), "org": S("组织编码（只允许 KDMCP_ALLOWED_ORGS 内）"),
                     "page_no": I("页码，默认 1"), "page_size": I("每页，默认 20，最大 200"),
                     "data": {"type": "object", "description": "按 API 要求放进 data 的参数（可选）"}}, ["form"]),
               "read_only", self.t_query, "erp"))
        r(Tool("kd_get_bill", "按单号回读", "按单号/编码回读一张单据，返回状态（中文）和关键字段。",
               _obj({"form": S("form_id 或中文名"), "number": S("单号或编码"), "org": S("组织编码")}, ["form", "number"]),
               "read_only", self.t_get_bill, "erp"))
        r(Tool("kd_check_node", "节点回读检查", "按 checks.json 对一个地图节点做声明式回读，返回每条检查是否通过。",
               _obj({"code": S("节点 code"), "org": S("组织编码")}, ["code"]), "read_only", self.t_check_node, "erp"))
        r(Tool("kd_verify_case", "验收用例核对", "执行一个验收/POC 用例的回读断言（格式见 evals/cases.example.json）。",
               _obj({"case": {"type": "object", "description": "用例 JSON：{id, org, assertions:[...]}"}}, ["case"]),
               "read_only", self.t_verify_case, "erp"))
        # 写（默认隐藏）
        r(Tool("kd_bill_operate", "单据操作链（写）",
               "保存/提交/审核等操作链：逐步执行并回读期望状态，失败即停返回 halted_at。仅 KDMCP_ENABLE_WRITE=1 时可用；"
               "medium 需 confirm=true；high 永不执行。",
               _obj({"form": S("form_id 或中文名"),
                     "ops": {"type": "array", "items": {"type": "string"}, "description": "如 [save, submit, audit]"},
                     "payload": {"type": "object", "description": "save 时的单据数据（必须含本组织）"},
                     "number": S("已有单据的单号（不 save 时必填）"),
                     "op_payload": {"type": "object", "description": "非 save 操作的请求 data（可选，默认 {numbers:[单号]}）"},
                     "org": S("组织编码"), "confirm": {"type": "boolean", "description": "medium 或超阈值时必须 true"}},
                    ["form", "ops"]),
               "low", self.t_operate, "write"))

    # ---------- 实现 ----------
    def t_setup(self):
        return setup_hooks.open_wizard()

    def t_status(self):
        return {
            "setup": setup_hooks.store.status("kingdee", env=setup_hooks.env_overrides()),
            "server": {"name": "kingdee-ai-suite-mcp", "version": __version__},
            "config": self.cfg.public(),
            "products": list_products(),
            "adapter": self.adapter.describe() if self.adapter else {"error": self.adapter_error},
            "knowledge": self.knowledge.stats(),
            "checks_loaded": len(self.checks),
            "redaction": self.redactor.describe(),
            "write_tools_visible": self.cfg.enable_write,
            "high_risk_list": risk.HIGH_RISK_LIST,
        }

    def t_pit_match(self, error_text, top=5):
        prod = []
        if self.adapter:
            for p in self.adapter.error_patterns():
                if any(s in error_text for s in p["signature"]):
                    prod.append(p)
        pits = self.knowledge.match_error(error_text, top=top)
        best = pits[0] if pits else None
        if prod:
            advice = f"产品接口层报错：{prod[0]['cause']} → {prod[0]['next_step']}"
        elif best and best["confidence"] == "high":
            advice = f"命中 {best['pit_id']}（{best['status']}）：照 next_step 做，并在线程里写明 PIT 编号"
        elif best:
            advice = "只有相似条目，先读候选 PIT 再判断；确认是新问题就起草新 PIT（填 error_signature / next_step）"
        else:
            advice = "未命中：按新问题分析，起草新 PIT（必须填 error_signature / next_step）"
        return {"advice": advice, "product_patterns": prod, "pit_matches": pits}

    def _draft_dir(self):
        d = self.cfg.env.get("KDMCP_PIT_DRAFT_DIR")
        if d:
            return Path(d)
        if self.cfg.knowledge_root:
            return Path(self.cfg.knowledge_root) / "04_踩坑库" / "_草稿"
        return self.cfg.log_dir.parent / "pit_drafts"

    def t_pit_draft(self, title, error_text, next_step, context="", halted_at="", suspected_cause="",
                    map_nodes=None, org="", force=False):
        from datetime import datetime
        m = self.knowledge.match_error(error_text, top=3)
        if m and m[0]["confidence"] == "high" and not force:
            return {"drafted": False, "reason": f"已高置信命中 {m[0]['pit_id']}，照它的 next_step 做；确认是新问题再带 force=true",
                    "pit_matches": m}
        now = datetime.now()
        did = "PIT-DRAFT-" + now.strftime("%Y%m%d-%H%M%S")
        nodes = map_nodes or []
        fams = sorted({f["id"] for x in m for f in x.get("families", [])}) if m else []
        q = lambda v: "'" + str(v).replace("'", "''") + "'"
        body = "\n".join([
            "---",
            f"title: {q(did + ' ' + title)}",
            "module: 04_踩坑库",
            "category: PIT草稿",
            f"pit_id: {did}",
            "pit_status: draft",
            f"map_nodes: [{', '.join(nodes)}]",
            f"families_suggested: [{', '.join(fams)}]",
            f"error_signature: [{q(error_text.strip()[:200])}]",
            f"next_step: {q(next_step)}",
            f"org: {q(org)}",
            f"product: {self.cfg.product}",
            f"updated: {now.strftime('%Y-%m-%d')}",
            "---",
            f"# {did}　{title}",
            "",
            f"- **报错原文**：`{error_text.strip()}`",
            f"- **场景**：{context or '（未填）'}",
            f"- **卡在哪步（halted_at）**：{halted_at or '（未填）'}",
            f"- **根因猜测**：{suspected_cause or '（待查）'}",
            f"- **下一步**：{next_step}",
            "- **相似 PIT**：" + ("；".join(f"{x['pit_id']}（{x['confidence']}，{x['score']}）" for x in m) or "无"),
            "",
            "> 草稿由 kdmcp 生成。审核线：验证后分配正式编号、补「根因 / 解法 / 判定规则」，移入 PIT/ 并更新地图 JSON。",
            "",
        ])
        d = self._draft_dir()
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"{did}.md"
        f.write_text(body, encoding="utf-8")
        return {"drafted": True, "draft_id": did, "file": str(f), "similar": m}

    def t_usage_stats(self, days=30):
        import time as _t
        cutoff = _t.time() - int(days) * 86400
        stats, total = {}, 0
        for f in sorted(Path(self.cfg.log_dir).glob("kdmcp-*.jsonl")):
            try:
                if f.stat().st_mtime < cutoff:
                    continue
                lines = f.read_text(encoding="utf-8").splitlines()
            except Exception:
                continue
            for line in lines:
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                s = stats.setdefault(r.get("tool"), {"calls": 0, "errors": 0, "ms": 0})
                s["calls"] += 1
                s["errors"] += r.get("outcome") == "error"
                s["ms"] += r.get("ms") or 0
                total += 1
        rows = [{"tool": k, "calls": v["calls"], "errors": v["errors"],
                 "error_rate": round(v["errors"] / v["calls"], 3), "avg_ms": v["ms"] // v["calls"]}
                for k, v in stats.items()]
        rows.sort(key=lambda x: (-x["errors"], -x["calls"]))
        drafts = len(list(self._draft_dir().glob("PIT-DRAFT-*.md"))) if self._draft_dir().exists() else 0
        return {"days": days, "total_calls": total, "by_tool": rows, "open_pit_drafts": drafts,
                "hint": "失败多的工具先修；kd_pit_match 低置信多 → 给相关 PIT 补 error_signature"}

    def t_risk(self, op="", description="", amount=None, org=None):
        cross = bool(org) and org not in self.guard.allowed
        return risk.classify(op, description, amount, self.cfg.confirm_amount, cross)

    def _status_names(self):
        return self.adapter.STATUS_NAMES if self.adapter else {}

    def t_plan(self, form, ops=None, number=None):
        ops = ops or ["save", "submit", "audit"]
        fname = form
        exp = {}
        names = self._status_names()
        if self.adapter:
            f = self.adapter.find_form(form)
            if f:
                fname = f"{f.name}（{f.form_id}）"
            exp = self.adapter.OP_EXPECTED_STATUS
        steps = []
        for i, op in enumerate(ops, 1):
            code = exp.get(op)
            st = f"{names.get(code, code)}（{code}）" if code else "按 SOP"
            rb = f"列表按单号{(' ' + number) if number else ''}查到 1 条，单据状态 = {names.get(code, code)}" if code else "回列表核对"
            if op == "audit":
                rb += "；下游单据能选到本单"
            steps.append({"step": i, "action": f"{op} {fname}", "expected_state": st, "readback": rb,
                          "risk": risk.classify(op)["tier"]})
        return {"steps": steps, "on_failure": "记录 halted_at（卡在哪步）+ 报错原文 + kd_pit_match 结果；从卡住的步骤续接，不重做前面已成功的步骤"}

    def t_catalog(self, keyword=None):
        if not self.adapter:
            raise NotConfigured(self.adapter_error)
        fs = self.adapter.forms()
        if keyword:
            fs = [f for f in fs if keyword.lower() in json.dumps(f.to_dict(), ensure_ascii=False).lower()]
        return {"product": self.adapter.product_id, "forms": [f.to_dict() for f in fs]}

    def t_ping(self):
        self._need_adapter()
        return self.adapter.ping()

    def t_query(self, form, filter="", fields="", org=None, page_no=1, page_size=20, data=None):
        self._need_adapter()
        f = self._form(form)
        o = self._org(org)
        page_size = max(1, min(int(page_size), 200))
        rows, res, warn = self._scoped_query(f, o, filter, fields or f.default_fields, page_no, page_size, data)
        return {"form": f.form_id, "org": o, "count": len(rows), "page_no": res.page_no,
                "last_page": res.last_page, "rows": rows, "warnings": warn,
                "endpoint_verified": f.verified}

    def t_get_bill(self, form, number, org=None):
        self._need_adapter()
        f = self._form(form)
        o = self._org(org)
        num = number.replace("'", "''")
        rows, _, warn = self._scoped_query(f, o, f"{f.number_field} = '{num}'", "", 1, 5)
        if not rows:
            return {"found": False, "form": f.form_id, "number": number, "org": o, "warnings": warn}
        row = rows[0]
        st = row.get(f.status_field)
        return {"found": True, "count": len(rows), "form": f.form_id, "number": number, "org": o,
                "status": st, "status_name": self._status_names().get(st, st), "row": row, "warnings": warn}

    def _run_assertions(self, assertions, org):
        results = []
        for a in assertions:
            try:
                f = self._form(a["form"])
                rows, _, warn = self._scoped_query(f, org, a.get("filter", ""), a.get("fields", ""), 1,
                                                   int(a.get("page_size", 200)))
                rres = evaluate(a, rows)
                rres["warnings"] = warn
                rres["verified_check"] = a.get("verified", True)
            except AdapterError as e:
                rres = {"desc": a.get("desc"), "passed": False, "error": self.explain_error(e)}
            results.append(rres)
        return results

    def t_check_node(self, code, org=None):
        self._need_adapter()
        o = self._org(org)
        items = [c for c in self.checks if c.get("node") == code]
        if not items:
            return {"node": code, "checks": [], "note": "该节点还没有 checks 定义，在 data/checks.json 或 KDMCP_CHECKS_FILE 里补"}
        res = self._run_assertions(items, o)
        return {"node": code, "org": o, "passed": all(r["passed"] for r in res), "checks": res}

    def t_verify_case(self, case):
        self._need_adapter()
        o = self._org(case.get("org"))
        res = self._run_assertions(case.get("assertions", []), o)
        return {"id": case.get("id"), "org": o, "passed": all(r["passed"] for r in res), "assertions": res}

    def t_operate(self, form, ops, payload=None, number=None, op_payload=None, org=None, confirm=False):
        if not self.cfg.enable_write:
            return {"error": "写操作未开启（KDMCP_ENABLE_WRITE=0）。按设计由浏览器自动化执行写入，OpenAPI 只做回读。"}
        self._need_adapter()
        f = self._form(form)
        o = self._org(org)
        ops = [x.lower() for x in ops]
        # 1) 风险闸门
        amt = risk.amount_in(payload) if payload else None
        for op in ops:
            rc = risk.classify(op, "", amt, self.cfg.confirm_amount)
            if rc["tier"] == "high":
                return {"error": f"{op} 属于高风险，MCP 不执行；请 负责人 确认后由人在界面操作", "risk": rc}
            if risk.tier_rank(rc["tier"]) > risk.tier_rank(self.cfg.max_risk):
                return {"error": f"{op} 等级 {rc['tier']} 超过 KDMCP_MAX_RISK={self.cfg.max_risk}", "risk": rc}
            if rc["needs_confirm"] and not confirm:
                return {"error": f"{op} 需要确认：在线程里说明后带 confirm=true 再调", "risk": rc}
        # 2) 组织闸门
        if "save" in ops:
            if not payload:
                return {"error": "save 需要 payload"}
            porgs = self.guard.payload_orgs(payload)
            if not porgs:
                return {"error": "payload 里找不到组织编码（如 org.number），拒绝保存"}
            bad = [x for x in porgs if x not in self.guard.allowed]
            if bad:
                return {"error": f"payload 含允许范围外组织 {bad}，属于跨组织写入，拒绝"}
            number = number or payload.get(f.number_field)
        elif not number:
            return {"error": "不含 save 时必须给 number"}
        else:
            chk = self.t_get_bill(f.form_id, number, o)
            if not chk.get("found"):
                return {"error": f"在 {o} 找不到 {number}，拒绝操作（可能属于其他组织）"}
        # 3) 逐步执行 + 回读
        done = []
        for op in ops:
            body = payload if op == "save" else (op_payload or {"numbers": [number]})
            try:
                resp = self.adapter.operate(f, op, body)
            except AdapterError as e:
                return {"ok": False, "halted_at": op, "completed": done, "error": self.explain_error(e),
                        "recovery_hint": f"从 {op} 续接，不要重做前面的步骤（重复 save 会生成重复单据）"}
            if not number and isinstance(resp.get("response"), dict):
                number = resp["response"].get(f.number_field) or resp["response"].get("billno")
            exp = self.adapter.OP_EXPECTED_STATUS.get(op)
            rb = self.t_get_bill(f.form_id, number, o) if number else {"found": False}
            step = {"op": op, "expected": exp, "readback": {k: rb.get(k) for k in ("found", "status", "status_name")}}
            done.append(step)
            if not rb.get("found") or (exp and rb.get("status") != exp):
                return {"ok": False, "halted_at": op, "completed": done,
                        "error": "回读与期望状态不一致（保存≠完成）",
                        "recovery_hint": "先刷新列表核对（F-STATE），再决定是否从该步续接"}
        return {"ok": True, "number": number, "completed": done}

    # ---------- 自检 ----------
    def selftest(self, connect=False):
        return self.redactor.apply(self._selftest(connect))

    def _selftest(self, connect=False):
        out = {"status": self.t_status(), "tools": [t.name for t in self.registry.visible_tools()]}
        out["sample_pit_match"] = self.t_pit_match("第3行：科目112：未录核算维度。", top=3)["pit_matches"][:3]
        if connect:
            try:
                out["ping"] = self.t_ping()
            except AdapterError as e:
                out["ping"] = self.explain_error(e)
        return out


class Server(StdioServer):
    def __init__(self, app):
        super().__init__("kingdee-ai-suite-mcp", __version__, INSTRUCTIONS, app.registry,
                         outbound=app.redactor.apply)
        self.app = app

    def selftest(self, connect=False):
        return self.app.selftest(connect)


def build_server(cfg):
    return Server(App(cfg))
