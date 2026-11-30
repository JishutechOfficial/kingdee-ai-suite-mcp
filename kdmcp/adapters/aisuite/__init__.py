"""金蝶AI套件 / Kingdee AI Suite / 星空旗舰版（苍穹平台）适配器。

环境变量（只放本机环境变量，不进仓库和文档）：
  KDMCP_AISUITE_BASE_URL      如 http://<host>:<port>/ierp
  KDMCP_AISUITE_ACCOUNT_ID    数据中心 ID（accountId）
  KDMCP_AISUITE_AUTH_MODE     oauth2（默认）| apptoken
  oauth2：
    KDMCP_AISUITE_CLIENT_ID       第三方应用「系统编码」
    KDMCP_AISUITE_CLIENT_SECRET   第三方应用「AccessToken 认证密钥」
    KDMCP_AISUITE_USERNAME        代理用户（专用只读账号，不要用 administrator）
  apptoken（旧接口 getAppToken.do + login.do）：
    KDMCP_AISUITE_APP_ID / KDMCP_AISUITE_APP_SECRET / KDMCP_AISUITE_TENANT_ID / KDMCP_AISUITE_USERNAME
    KDMCP_AISUITE_USERTYPE        login.do 的 usertype，默认 UserName
  可选：
    KDMCP_AISUITE_LANGUAGE        默认 zh_CN
    KDMCP_AISUITE_TOKEN_TTL       令牌缓存秒数，默认 6600（官方资料说 2 小时，提前 10 分钟刷新）
    KDMCP_AISUITE_TS_FORMAT       getToken 的 timestamp 格式，默认 %Y-%m-%d %H:%M:%S（UTC）
    KDMCP_AISUITE_TIMEOUT         秒，默认 30
    KDMCP_AISUITE_NO_PROXY        1 = 不走系统代理（内网 IP 时用）
    KDMCP_AISUITE_FORMS_FILE      本地表单目录覆盖 JSON
"""
import json
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

from ..base import AdapterError, NotConfigured, ProductAdapter, QueryResult
from . import errors as aerr
from .forms import load_forms


class AISuiteAdapter(ProductAdapter):
    product_id = "aisuite"
    product_name = "金蝶AI套件 / Kingdee AI Suite（苍穹）"
    STATUS_NAMES = {"A": "暂存", "B": "已提交", "C": "已审核", "D": "重新审核"}
    OP_EXPECTED_STATUS = {"save": "A", "submit": "B", "audit": "C", "unsubmit": "A", "unaudit": "A"}
    AUTH_LOCK_SECONDS = 600  # 认证失败后本进程暂停再试，防止触发 5 次锁定

    def __init__(self, env):
        super().__init__(env)
        g = lambda k, d="": (env.get("KDMCP_AISUITE_" + k) or d).strip()
        self.base_url = g("BASE_URL").rstrip("/")
        self.account_id = g("ACCOUNT_ID")
        self.auth_mode = g("AUTH_MODE", "oauth2").lower()
        self.client_id = g("CLIENT_ID")
        self._client_secret = g("CLIENT_SECRET")
        self.username = g("USERNAME")
        self.app_id = g("APP_ID")
        self._app_secret = g("APP_SECRET")
        self.tenant_id = g("TENANT_ID")
        self.usertype = g("USERTYPE", "UserName")
        self.language = g("LANGUAGE", "zh_CN")
        self.token_ttl = int(g("TOKEN_TTL", "6600") or 6600)
        self.ts_format = g("TS_FORMAT", "%Y-%m-%d %H:%M:%S")
        self.timeout = float(g("TIMEOUT", "30") or 30)
        self.no_proxy = g("NO_PROXY") in ("1", "true", "yes")
        self._forms = load_forms(g("FORMS_FILE") or None)
        self._token = None
        self._token_at = 0.0
        self._auth_blocked_until = 0.0
        self._last_auth_error = None
        handlers = [urllib.request.ProxyHandler({})] if self.no_proxy else []
        self._opener = urllib.request.build_opener(*handlers)

    # ---------- 描述 ----------
    def missing_settings(self):
        need = ["BASE_URL", "ACCOUNT_ID", "USERNAME"]
        if self.auth_mode == "apptoken":
            need += ["APP_ID", "APP_SECRET"]
        else:
            need += ["CLIENT_ID", "CLIENT_SECRET"]
        vals = {"BASE_URL": self.base_url, "ACCOUNT_ID": self.account_id, "USERNAME": self.username,
                "APP_ID": self.app_id, "APP_SECRET": self._app_secret,
                "CLIENT_ID": self.client_id, "CLIENT_SECRET": self._client_secret}
        return ["KDMCP_AISUITE_" + k for k in need if not vals.get(k)]

    def describe(self):
        return {
            "product": self.product_id,
            "name": self.product_name,
            "base_url": self.base_url or None,
            "account_id_set": bool(self.account_id),
            "auth_mode": self.auth_mode,
            "username": self.username or None,
            "client_id_set": bool(self.client_id),
            "secret_set": bool(self._client_secret or self._app_secret),
            "missing_settings": self.missing_settings(),
            "token_cached": bool(self._token),
            "token_age_s": int(time.time() - self._token_at) if self._token else None,
            "auth_blocked_for_s": max(0, int(self._auth_blocked_until - time.time())),
            "last_auth_error": self._last_auth_error,
        }

    def forms(self):
        return self._forms

    def error_patterns(self):
        return aerr.PATTERNS

    # ---------- HTTP ----------
    def _post(self, path, body, token=None):
        url = self.base_url + path
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json;charset=utf-8", "charset": "utf-8"}
        if token:
            # 资料：header 名为 access_token；部分 Nginx 丢弃带下划线的头，同时发 accesstoken
            headers["access_token"] = token
            headers["accesstoken"] = token
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with self._opener.open(req, timeout=self.timeout) as resp:
                status, text = resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            status, text = e.code, e.read().decode("utf-8", "replace")
        except urllib.error.URLError as e:
            raise AdapterError(f"连不上 {self.base_url}：{e.reason}", hint="检查地址、端口、网络或代理（内网可设 KDMCP_AISUITE_NO_PROXY=1）")
        try:
            obj = json.loads(text) if text else {}
        except json.JSONDecodeError:
            obj = {"_text": text[:2000]}
        return status, obj

    @staticmethod
    def _msg(obj):
        if not isinstance(obj, dict):
            return str(obj)[:500]
        for k in ("message", "errorMessage", "msg", "error_desc", "description", "_text"):
            if obj.get(k):
                return str(obj[k])
        d = obj.get("data")
        if isinstance(d, dict):
            for k in ("message", "error_desc", "errorMessage"):
                if d.get(k):
                    return str(d[k])
        return json.dumps(obj, ensure_ascii=False)[:500]

    def _raise(self, status, obj, what):
        msg = self._msg(obj)
        code = obj.get("errorCode") if isinstance(obj, dict) else None
        hits = aerr.match(f"{status} {code} {msg}")
        raise AdapterError(f"{what}失败（HTTP {status}）：{msg}", code=code, http_status=status,
                           raw=msg, hint=hits[0]["next_step"] if hits else None)

    # ---------- 认证 ----------
    def _authenticate(self):
        miss = self.missing_settings()
        if miss:
            raise NotConfigured("缺少环境变量：" + ", ".join(miss))
        now = time.time()
        if now < self._auth_blocked_until:
            raise AdapterError(
                f"上次认证失败，本进程暂停认证 {int(self._auth_blocked_until - now)} 秒（防止 5 次错密钥锁定）",
                raw=self._last_auth_error, hint="先核对环境变量，再重启 MCP 服务")
        try:
            token = self._get_token_oauth2() if self.auth_mode != "apptoken" else self._get_token_apptoken()
        except AdapterError as e:
            self._auth_blocked_until = time.time() + self.AUTH_LOCK_SECONDS
            self._last_auth_error = str(e)
            raise
        self._token, self._token_at, self._last_auth_error = token, time.time(), None
        return token

    @staticmethod
    def _find_token(obj, *keys):
        if not isinstance(obj, dict):
            return None
        d = obj.get("data") if isinstance(obj.get("data"), dict) else {}
        for k in keys:
            if d.get(k):
                return d[k]
            if obj.get(k):
                return obj[k]
        return None

    def _get_token_oauth2(self):
        body = {
            "client_id": self.client_id,
            "client_secret": self._client_secret,
            "username": self.username,
            "accountId": self.account_id,
            "nonce": uuid.uuid4().hex[:16],
            "timestamp": datetime.now(timezone.utc).strftime(self.ts_format),
            "language": self.language,
        }
        status, obj = self._post("/kapi/oauth2/getToken", body)
        tok = self._find_token(obj, "access_token", "accessToken", "token")
        if status != 200 or not tok:
            self._raise(status, obj, "获取 access_token ")
        return tok

    def _get_token_apptoken(self):
        status, obj = self._post("/api/getAppToken.do", {
            "appId": self.app_id, "appSecuret": self._app_secret,  # 官方字段拼写即 appSecuret
            "tenantid": self.tenant_id, "accountId": self.account_id, "language": self.language})
        app_token = self._find_token(obj, "app_token")
        if status != 200 or not app_token:
            self._raise(status, obj, "getAppToken ")
        status, obj = self._post("/api/login.do", {
            "user": self.username, "apptoken": app_token, "tenantid": self.tenant_id,
            "accountId": self.account_id, "usertype": self.usertype, "language": self.language})
        tok = self._find_token(obj, "access_token")
        if status != 200 or not tok:
            self._raise(status, obj, "login ")
        return tok

    def _token_valid(self):
        return self._token and (time.time() - self._token_at) < self.token_ttl

    def _call(self, path, body):
        """带令牌调用；401 时作废令牌重新认证一次（会话重登，借鉴 KingdeeMCP）。"""
        token = self._token if self._token_valid() else self._authenticate()
        status, obj = self._post(path, body, token)
        if status == 401:
            self._token = None
            token = self._authenticate()
            status, obj = self._post(path, body, token)
        ok = status == 200 and isinstance(obj, dict) and (
            obj.get("status") is True or str(obj.get("errorCode", "0")) in ("0", "", "None")
            and obj.get("status") is not False)
        if not ok:
            self._raise(status, obj, f"调用 {path} ")
        return obj

    def ping(self):
        self._token = None
        self._authenticate()
        return {"ok": True, "auth_mode": self.auth_mode, "token_ttl_s": self.token_ttl}

    # ---------- 查询 / 操作 ----------
    def _path(self, form, op):
        if not form.app:
            raise AdapterError(f"表单 {form.form_id} 没有配置 app 段，无法拼 URL")
        return f"/kapi/v2/{form.app}/{form.form_id}/{op}"

    def query(self, form, filter="", fields="", page_no=1, page_size=20, data=None):
        body = {"data": data or {}, "pageNo": int(page_no), "pageSize": int(page_size)}
        if filter:
            body["filter"] = filter
        if fields:
            body["selectFields"] = fields
        obj = self._call(self._path(form, "query"), body)
        d = obj.get("data")
        if isinstance(d, list):
            rows, meta = d, {}
        elif isinstance(d, dict):
            rows = d.get("rows") or d.get("list") or d.get("records") or []
            meta = {k: v for k, v in d.items() if k not in ("rows", "list", "records")}
        else:
            rows, meta = [], {}
        return QueryResult(rows=rows, page_no=int(meta.get("pageNo", page_no)),
                           page_size=int(meta.get("pageSize", page_size)),
                           last_page=bool(meta.get("lastPage", len(rows) < int(page_size))),
                           raw_meta=meta)

    def operate(self, form, op, payload):
        obj = self._call(self._path(form, op), {"data": payload})
        return {"ok": True, "response": obj.get("data")}
