"""风险分级（对应 00_系统总览/06_高风险操作清单）。产品线无关。

read_only：查询、回读 → 直接做
low：在本组织新建并保存/提交/审核单据、基础资料 → 直接做，必须回读留证据
medium：反审核、撤销、作废、关闭、下推、批量导入 → 需 confirm=true，并在线程里说明
high：删除已审核数据、结束初始化/反初始化、启用或改核算范围、改预置模板/预置科目影响因素、
      结账/反结账、变更单生效/合同生效（不可撤回）、影响其他组织 → MCP 永远不执行，只返回“需 负责人 确认、人工操作”
"""
import re

TIERS = ["read_only", "low", "medium", "high"]

OP_TIER = {
    "query": "read_only", "view": "read_only", "get": "read_only", "load": "read_only",
    "save": "low", "submit": "low", "audit": "low", "batchsave": "low",
    "unsubmit": "medium", "unaudit": "medium", "close": "medium", "unclose": "medium",
    "disable": "medium", "enable": "medium", "push": "medium", "import": "medium", "cancel": "medium",
    "delete": "high", "endinit": "high", "unendinit": "high", "closeperiod": "high",
    "reverseclose": "high", "antiaudit_all": "high",
}

HIGH_KEYWORDS = ["删除", "结束初始化", "反结束初始化", "反初始化", "启用存货核算", "核算范围", "预置模板",
                 "TOAV", "预置科目影响因素", "SYS_KMXYXS", "反结账", "结账", "副账簿", "其他组织", "跨组织",
                 "账簿结构", "计价方法", "启用期间", "版本管理", "变更单生效", "合同生效"]
MEDIUM_KEYWORDS = ["反审核", "撤销", "作废", "关闭", "下推", "批量", "导入", "禁用", "反过账"]

HIGH_RISK_LIST = [
    "删除已审核数据", "结束初始化 / 反结束初始化", "启用存货核算或修改核算范围", "修改预置凭证模板（如 TOAV0050）",
    "修改预置科目影响因素（如 SYS_KMXYXS004）", "期末结账 / 反结账", "影响其他组织的配置或共享对象",
    "账簿结构、计价方法、启用期间、物料版本管理等不可逆决策",
    "变更单生效 / 合同生效（生效后无法撤回）",
]

ACTION = {
    "read_only": "直接做",
    "low": "直接做；必须回读并留证据（单号、状态）",
    "medium": "先在线程里说明，调用时带 confirm=true；做完回读",
    "high": "停下，等 负责人 明确确认；由人在界面操作，MCP 不执行",
}


def tier_rank(t):
    return TIERS.index(t) if t in TIERS else len(TIERS)


def classify(op: str = "", description: str = "", amount: float | None = None,
             confirm_amount: float | None = None, cross_org: bool = False):
    reasons = []
    tier = OP_TIER.get((op or "").lower().replace("_", ""), None)
    if tier:
        reasons.append(f"操作 {op} → {tier}")
    else:
        tier = "read_only" if not op and not description else "low"
    text = description or ""
    for k in HIGH_KEYWORDS:
        if k.lower() in text.lower():
            # “结账”命中但上下文是“结账列表核对”之类查询，仍按高风险提示，由人判断
            if tier_rank("high") > tier_rank(tier):
                tier = "high"
            reasons.append(f"关键词「{k}」→ high")
            break
    else:
        for k in MEDIUM_KEYWORDS:
            if k in text and tier_rank("medium") > tier_rank(tier):
                tier = "medium"
                reasons.append(f"关键词「{k}」→ medium")
                break
    if cross_org:
        tier = "high"
        reasons.append("涉及允许范围外的组织 → high")
    needs_confirm = tier in ("medium", "high")
    if amount is not None and confirm_amount is not None and amount > confirm_amount and tier != "high":
        needs_confirm = True
        reasons.append(f"金额 {amount} 超过确认阈值 {confirm_amount}")
    return {"tier": tier, "needs_confirm": needs_confirm, "action": ACTION.get(tier),
            "reasons": reasons, "mcp_will_execute": tier != "high"}


def amount_in(payload) -> float | None:
    """从单据载荷里找最大的金额字段，用于阈值确认。"""
    best = None

    def walk(o):
        nonlocal best
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, (int, float)) and re.search(r"amount|allamount|金额", str(k), re.I):
                    best = v if best is None else max(best, v)
                else:
                    walk(v)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(payload)
    return best
