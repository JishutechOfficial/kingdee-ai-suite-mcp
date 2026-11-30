"""产品线适配器接口。

新增产品线（K/3 Cloud、云星辰、EAS…）= 新建一个子包，实现 ProductAdapter，
在 adapters/__init__.py 的 REGISTRY 登记。通用工具层不需要改。
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class AdapterError(Exception):
    """适配器报错。code 是产品原始错误码，raw 是原文（用于 PIT 签名匹配）。"""

    def __init__(self, message, code=None, http_status=None, raw=None, hint=None):
        super().__init__(message)
        self.code = code
        self.http_status = http_status
        self.raw = raw
        self.hint = hint

    def to_dict(self):
        return {"error": str(self), "code": self.code, "http_status": self.http_status,
                "hint": self.hint, "raw": self.raw}


class NotConfigured(AdapterError):
    pass


@dataclass
class FormInfo:
    form_id: str                 # 表单标识，如 sm_salorder
    name: str                    # 中文名
    app: str = ""                # 产品内应用/模块段（AI Suite 用于拼 URL）
    aliases: list = field(default_factory=list)
    kind: str = "bill"           # bill | basedata | voucher
    number_field: str = "billno"
    status_field: str = "billstatus"
    org_filter: str = ""         # 组织过滤模板，{org} 占位，如 "org.number = '{org}'"
    org_row_keys: list = field(default_factory=list)  # 结果行里表示组织编码的字段
    default_fields: str = ""
    verified: bool = False       # 端点是否已在真实环境验证
    note: str = ""

    def to_dict(self):
        return dict(self.__dict__)


@dataclass
class QueryResult:
    rows: list
    page_no: int = 1
    page_size: int = 20
    last_page: bool = True
    raw_meta: dict = field(default_factory=dict)


class ProductAdapter(ABC):
    product_id = "base"
    product_name = "base"
    # 单据状态码 → 中文（三段式执行的期望状态用）
    STATUS_NAMES = {}
    # 操作 → 期望状态码
    OP_EXPECTED_STATUS = {}

    def __init__(self, env: dict):
        self.env = env

    # ---- 描述 ----
    @abstractmethod
    def describe(self) -> dict:
        """连接配置（不含密钥）、认证方式、令牌状态。"""

    @abstractmethod
    def forms(self) -> list:
        """表单目录 list[FormInfo]。"""

    def find_form(self, key: str):
        key_l = (key or "").strip().lower()
        for f in self.forms():
            if key_l in (f.form_id.lower(), f.name.lower()) or key_l in [a.lower() for a in f.aliases]:
                return f
        return None

    def error_patterns(self) -> list:
        """产品级报错签名：[{signature, cause, next_step}]。"""
        return []

    # ---- 连接 ----
    @abstractmethod
    def ping(self) -> dict:
        """认证一次，返回令牌状态（不返回令牌本身）。"""

    @abstractmethod
    def query(self, form: FormInfo, filter: str = "", fields: str = "", page_no: int = 1,
              page_size: int = 20, data: dict | None = None) -> QueryResult:
        """只读查询。"""

    def operate(self, form: FormInfo, op: str, payload: dict) -> dict:
        """写操作（save/submit/audit…）。默认未实现。"""
        raise AdapterError(f"{self.product_name} 适配器未实现写操作 {op}")
