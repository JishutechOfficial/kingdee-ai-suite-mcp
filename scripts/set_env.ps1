# 交互设置本机「用户环境变量」（只存在 Windows 用户环境里，不写任何文件）。
# 用法：右键 → 使用 PowerShell 运行，或在 PowerShell 里：powershell -ExecutionPolicy Bypass -File scripts\set_env.ps1
# 设置后需重启 Claude Desktop / Cursor / 终端才生效。直接回车 = 保留当前值。

function Ask($name, $prompt, $default = "") {
    $cur = [Environment]::GetEnvironmentVariable($name, "User")
    if (-not $cur) { $cur = $default }
    $v = Read-Host "$prompt [$cur]"
    if (-not $v) { $v = $cur }
    if ($v) { [Environment]::SetEnvironmentVariable($name, $v, "User") }
}

function AskSecret($name, $prompt) {
    $has = [Environment]::GetEnvironmentVariable($name, "User")
    $hint = if ($has) { "已设置，回车保留" } else { "未设置" }
    $s = Read-Host "$prompt（$hint）" -AsSecureString
    $plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))
    if ($plain) { [Environment]::SetEnvironmentVariable($name, $plain, "User") }
}

$here = Split-Path -Parent $PSScriptRoot
$kroot = Join-Path (Split-Path -Parent (Split-Path -Parent $here)) "00 AI交付管理系统"

Write-Host "== Kingdee AI Suite MCP 环境变量设置 ==" -ForegroundColor Cyan
Ask "KDMCP_PRODUCT" "产品线" "aisuite"
Ask "KDMCP_KNOWLEDGE_ROOT" "知识库文件夹" $kroot
Ask "KDMCP_ALLOWED_ORGS" "允许的组织编码（逗号分隔）" "DEMO"
Ask "KDMCP_ENABLE_WRITE" "开启写工具？0=只读" "0"
Ask "KDMCP_AISUITE_BASE_URL" "金蝶地址（到 /ierp 为止）" ""
Ask "KDMCP_AISUITE_ACCOUNT_ID" "数据中心 ID（accountId）" ""
Ask "KDMCP_AISUITE_AUTH_MODE" "认证方式 oauth2 / apptoken" "oauth2"
Ask "KDMCP_AISUITE_CLIENT_ID" "第三方应用系统编码（client_id）" ""
AskSecret "KDMCP_AISUITE_CLIENT_SECRET" "AccessToken 认证密钥（输入不显示）"
Ask "KDMCP_AISUITE_USERNAME" "专用只读账号" ""
Ask "KDMCP_AISUITE_NO_PROXY" "内网地址不走代理？1=是" "1"
Write-Host "完成。请重启 MCP 客户端和终端，然后运行 scripts\doctor.cmd 自检。" -ForegroundColor Green
