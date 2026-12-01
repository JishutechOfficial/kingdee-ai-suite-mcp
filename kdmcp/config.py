"""配置来源（高 → 低）：进程环境变量 > 共享配置（配置向导写入，见 kdmcp/setup_hooks.py 与 jishu_setup/）。
密钥绝不写进代码、仓库、日志或知识库：配置向导把密钥存进系统凭据管理器。
推荐用配置向导填写：让 AI 调用 kd_setup，或运行 scripts/setup.cmd。下面的变量名同时是共享配置里的键名。

通用：
  KDMCP_PRODUCT            产品线适配器，默认 aisuite（目前唯一实现）
  KDMCP_KNOWLEDGE_ROOT     「00 AI交付管理系统」文件夹路径（地图 / SOP / PIT）
  KDMCP_MAP_JSON           地图 JSON，默认 <ROOT>/02_实施地图/kingdee-implementation-map.json
  KDMCP_ALLOWED_ORGS       允许读写的组织编码，逗号分隔，如 DEMO。为空时拒绝一切 ERP 调用
  KDMCP_ENABLE_WRITE       1 才开放写工具（默认 0：只读）
  KDMCP_MAX_RISK           写操作允许的最高等级 low|medium（high 永远不由 MCP 执行）
  KDMCP_CONFIRM_AMOUNT     单据金额超过此值需 confirm=true（可选）
  KDMCP_LOG_DIR            调用日志目录，默认 ~/.kdmcp/logs
  KDMCP_REDACT_FILE        出口脱敏映射表，默认 ~/.kdmcp/redact.json（见 kdmcp/core/redact.py）
  KDMCP_REDACT             追加的简单脱敏映射，如 "CUST_A=DEMO;张三=负责人"
产品线专属变量见各适配器（如 kdmcp/adapters/aisuite/__init__.py）。
"""
import os
from dataclasses import dataclass, field
from pathlib import Path


def _bool(v, default=False):
    if v is None or v == "":
        return default
    return str(v).strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Config:
    product: str = "aisuite"
    knowledge_root: Path | None = None
    map_json: Path | None = None
    allowed_orgs: list = field(default_factory=list)
    enable_write: bool = False
    max_risk: str = "low"
    confirm_amount: float | None = None
    log_dir: Path = Path.home() / ".kdmcp" / "logs"
    redact_file: Path | None = None
    env: dict = field(default_factory=dict)  # 适配器自己取专属变量
    from_os: bool = False                    # True = 读的是本机环境 + 共享配置（可热重载）

    def public(self):
        """可展示的配置（无密钥）。"""
        return {
            "product": self.product,
            "knowledge_root": str(self.knowledge_root) if self.knowledge_root else None,
            "map_json": str(self.map_json) if self.map_json else None,
            "allowed_orgs": self.allowed_orgs,
            "enable_write": self.enable_write,
            "max_risk": self.max_risk,
            "confirm_amount": self.confirm_amount,
            "log_dir": str(self.log_dir),
        }


def load_config(env=None) -> Config:
    from_os = env is None
    if from_os:
        from .setup_hooks import merged_env
        env = merged_env()
    else:
        env = dict(env)
    rf = env.get("KDMCP_REDACT_FILE")
    if rf:
        rf = Path(rf)
    elif from_os:  # 显式传入 env（测试）时不读本机默认映射表，保持可复现
        rf = Path.home() / ".kdmcp" / "redact.json"
    root = env.get("KDMCP_KNOWLEDGE_ROOT")
    root = Path(root) if root else None
    if root is None and "KDMCP_NO_AUTODETECT" not in env:
        # 自动识别：<产品文件夹>\<任意子文件夹>\kingdee-ai-suite-mcp → <产品文件夹>\00 AI交付管理系统
        guess = Path(__file__).resolve().parent.parent.parent.parent / "00 AI交付管理系统"
        if guess.exists():
            root = guess
    mj = env.get("KDMCP_MAP_JSON")
    if mj:
        mj = Path(mj)
    elif root:
        mj = root / "02_实施地图" / "kingdee-implementation-map.json"
    orgs = [o.strip() for o in env.get("KDMCP_ALLOWED_ORGS", "").split(",") if o.strip()]
    amt = env.get("KDMCP_CONFIRM_AMOUNT")
    max_risk = (env.get("KDMCP_MAX_RISK") or "low").strip().lower()
    if max_risk not in ("low", "medium"):
        max_risk = "low"
    return Config(
        product=(env.get("KDMCP_PRODUCT") or "aisuite").strip().lower(),
        knowledge_root=root,
        map_json=mj,
        allowed_orgs=orgs,
        enable_write=_bool(env.get("KDMCP_ENABLE_WRITE")),
        max_risk=max_risk,
        confirm_amount=float(amt) if amt else None,
        log_dir=Path(env.get("KDMCP_LOG_DIR") or (Path.home() / ".kdmcp" / "logs")),
        redact_file=rf or None,
        env=env,
        from_os=from_os,
    )
