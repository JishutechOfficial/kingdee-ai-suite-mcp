"""金蝶AI套件 OpenAPI 已知报错签名 → 原因 → 下一步。

来源：公开资料整理（未在 DEMO 实测的标 verified=False）。业务报错（凭证模板、管控策略…）
不在这里，交给通用 PIT 库匹配。
"""

PATTERNS = [
    {"signature": ["未经授权的访问", "401"], "cause": "没有令牌或令牌过期（默认约 2 小时）",
     "next_step": "适配器会自动重新取一次令牌；仍失败就检查第三方应用是否启用", "verified": False},
    {"signature": ["连续5次", "已锁定", "180秒"], "cause": "client_id / client_secret 连续错 5 次，应用被锁 180 秒",
     "next_step": "停止重试，核对环境变量里的系统编码和 AccessToken 认证密钥，180 秒后再试一次", "verified": False},
    {"signature": ["需要第三方应用授权", "403"], "cause": "路径对了，但该 API 开了第三方应用授权而当前认证方式不对",
     "next_step": "改用 oauth2 认证（client_id/client_secret），或在 OpenAPI 管理里给该应用授权此 API", "verified": False},
    {"signature": ["Cannot found OpenAPI", "disabled", "404"], "cause": "路径错（app 段不等于表单前缀）或 API 未发布/未启用",
     "next_step": "用 kd_form_catalog 核对 app 段；到【开放服务云】→【OpenAPI】确认该表单 API 已启用", "verified": False},
    {"signature": ["请求参数没有 data 数据"], "cause": "请求体缺 data 键",
     "next_step": "请求体必须带 \"data\": {}（适配器已默认带上）", "verified": False},
    {"signature": ["页大小pageSize不能为空"], "cause": "pageSize 放进了 data 里",
     "next_step": "pageNo/pageSize 放在请求体顶层", "verified": False},
    {"signature": ["代理用户为空", "不在代理用户中"], "cause": "第三方应用开了代理用户控制，username 不在名单里",
     "next_step": "在第三方应用的代理用户里加上专用只读账号", "verified": False},
    {"signature": ["用户无效或不可用"], "cause": "username 不存在或被禁用",
     "next_step": "核对 KDMCP_AISUITE_USERNAME", "verified": False},
    {"signature": ["nonce", "已经调用过了"], "cause": "nonce 重复",
     "next_step": "每次取令牌用新 nonce（适配器已自动生成）", "verified": False},
    {"signature": ["在系统中不存在或未启用"], "cause": "client_id 错，或 accountId（数据中心）错",
     "next_step": "核对 KDMCP_AISUITE_ACCOUNT_ID 与第三方应用所在数据中心", "verified": False},
    {"signature": ["密钥验证失败", "client_secret）不正确"], "cause": "client_secret 错",
     "next_step": "只核对一次密钥再试，不要循环重试（5 次锁 180 秒）", "verified": False},
]


def match(text: str):
    t = (text or "")
    hits = []
    for p in PATTERNS:
        n = sum(1 for s in p["signature"] if s and s in t)
        if n:
            hits.append((n, p))
    hits.sort(key=lambda x: -x[0])
    return [h[1] for h in hits]
