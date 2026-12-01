---
title: 'Kingdee AI Suite MCP 安装与各平台接入'
module: 09_系统原型
category: MCP 工具层
roles: [实施顾问, 项目经理]
tags: [MCP, 安装, 豆包, 千问, DeepSeek, 元宝, Kimi, ChatGPT, Gemini, Meta AI, Claude, Copilot, Cursor]
updated: 2026-12-01
---
# 安装与各平台接入（v1.0.0）

v1.0.0 只提供 **stdio（本机进程）** 一种接入方式：AI 客户端在你的电脑上启动 `python run_server.py`，通过标准输入输出通信。全程本地运行，不用 pip 安装任何包，默认只读。
只能连**远程 HTTP / SSE** 地址的平台（ChatGPT、Gemini 网页版、Meta AI 等）需等待远程版本（Streamable HTTP，计划中）。

> 核实日期：2026-12-01。中美各取用户量前 5 的 AI 平台：国内按 QuestMobile 2026 年 8 月月活榜（App + PC 网页合计）；美国按各公司公布或 Sensor Tower 估算的月活（日期见表，口径不同，只作排序参考）。客户端更新很快，入口以你手上的版本为准。标「待核实」的项，是没找到官方文档、只有第三方资料的说法。来源见文末。

## 0. 先准备

1. 安装 **Python 3.10 或更高版本**，命令行里 `python --version` 能看到版本号（如果只有 `py`，下面的 `python` 都换成 `py`）。
2. 下载代码：`git clone https://github.com/JishutechOfficial/kingdee-ai-suite-mcp.git`，或在 GitHub 页面点 Code → Download ZIP 后解压。记下文件夹位置，下文统一写作 `<MCP 安装目录>`，请换成你自己的路径。
3. 在 `<MCP 安装目录>` 里跑自检：

   ```powershell
   python -m kdmcp --selftest                # 知识库加载与连接配置（不打印密钥）
   python -m unittest discover -s tests      # 可选：离线测试，不连接任何系统
   ```

4. 双击 `scripts\doctor.cmd`，看到「结论：可以使用」即可。ERP 变量未齐只是 ⚠️，不影响知识工具。
5. 知识库不在默认位置时，设置环境变量 `KDMCP_KNOWLEDGE_ROOT=<知识库文件夹路径>`。
6. 要连金蝶 ERP 时，按 [第 6 节](#6-连接金蝶-erp-与首次只读实测) 运行 `scripts\set_env.ps1` 设置环境变量。**连接地址、账号、密钥只存在 Windows 用户环境变量里，不要贴进任何平台的配置界面或聊天框。** 客户端配置里只需要下面这一组值，ERP 变量会从用户环境自动继承。

所有支持本地 MCP 的平台，填的都是同一组值：

| 项 | 值 |
|---|---|
| 名称 | `kingdee-ai-suite` |
| 类型 | `stdio`（有的界面叫「本地」「命令行」「STDIO」） |
| 命令 | `python`（找不到时填 Python 的完整路径，如 `C:\DEMO\Python312\python.exe`） |
| 参数 | `<MCP 安装目录>\run_server.py`（只有这一个） |
| 环境变量 | `PYTHONIOENCODING=utf-8`（防中文乱码） |

通用 JSON（多数客户端的 `mcpServers` 格式，与 `docs/claude_desktop_config.example.json` 相同）：

```json
{
  "mcpServers": {
    "kingdee-ai-suite": {
      "command": "python",
      "args": ["<MCP 安装目录>\\run_server.py"],
      "env": {"PYTHONIOENCODING": "utf-8"}
    }
  }
}
```

> Windows 路径在 JSON 里要写成双反斜杠 `\\`，或者改用正斜杠，如 `C:/DEMO/kingdee-ai-suite-mcp/run_server.py`。

## 1. 总览

### 中国前 5（按月活排序）

| # | 平台 | 月活 | 能否接入本 MCP | 在哪里配置 / 替代方式 |
|---|---|---|---|---|
| 1 | 豆包 | 约 3.82 亿 | **能**（电脑版，本地 STDIO） | 技能 · 连接器 · 伙伴 → 新建自定义连接器，见 [3.1](#31-豆包电脑版) |
| 2 | 千问 | 约 1.67 亿 | 千问应用：暂不支持；**千问办公**桌面端：能 | 见 [3.2](#32-千问办公桌面端) |
| 3 | DeepSeek | 第 3 名 | 暂不支持 | 官方应用没有自定义 MCP 入口；改用 Cherry Studio 或 Chatbox 接入 DeepSeek 模型，见 [3.3](#33-deepseek) |
| 4 | 腾讯元宝 | 约 8870 万 | 暂不支持 | 改用腾讯 **WorkBuddy** 桌面端，或 Cherry Studio / Chatbox，见 [3.4](#34-腾讯元宝workbuddy) |
| 5 | Kimi | 约 5000 万 | 暂不支持 | 改用 Cherry Studio 或 Chatbox 接入 Kimi 模型，见 [3.5](#35-kimi) |

数据：QuestMobile，统计截至 2026 年 8 月底（经网易、知乎转载）。「暂不支持」= 截至核实日期没查到该应用能添加自定义 MCP 的官方说明。

### 美国前 5（按月活排序）

| # | 平台 | 月活（来源、日期） | 能否接入本 MCP | 在哪里配置 / 替代方式 |
|---|---|---|---|---|
| 1 | ChatGPT | 超 11 亿（Sensor Tower，2026-05） | 不能，**远程版本计划中** | 设置 → Apps → 高级设置 → 开发者模式，只能填远程 SSE / Streamable HTTP 网址；现在请改用 Cherry Studio / Chatbox（可选 OpenAI 模型） |
| 2 | Gemini | 超 10 亿（Google，2026-08） | 不能，**远程版本计划中** | 网页版只能填公网 MCP 网址；现在请改用 Gemini CLI，见 [2.2](#22-chatgptgeminimeta-ai远程版本计划中) |
| 3 | Meta AI | 约 10 亿（Meta，2025-05 最近一次公布） | 不能，**远程版本计划中** | 只能连公网 HTTPS 地址；现在请改用 Cherry Studio 或 Chatbox |
| 4 | Claude | 约 2.45 亿（Sensor Tower，2026-06） | **能**（Claude Desktop、Claude Code） | 见 [2.1](#21-claude-desktop--claude-code) |
| 5 | Microsoft Copilot | 约 1.5 亿（Microsoft，2026-01，含企业版） | 消费版暂不支持 | 改用 VS Code 里的 GitHub Copilot，见 [2.3](#23-microsoft-copilot--vs-code-github-copilot) |

### 其他常用客户端

| 平台 | 能否接入 | 说明 |
|---|---|---|
| Cherry Studio | **能** | 可接 DeepSeek、Kimi、千问、OpenAI、Gemini 等模型，见 [5.1](#51-cherry-studio) |
| Chatbox | **能**（1.14 及以上） | 见 [5.2](#52-chatbox) |
| Cursor | **能** | 见 [4.1](#41-cursor) |
| Gemini CLI | **能** | 见 [4.2](#42-gemini-cli) |

## 2. 美国平台

### 2.1 Claude Desktop / Claude Code

**支持情况**：能，本地 stdio。

**Claude Desktop**

- 配置位置：设置 → 开发者 → 编辑配置，打开 `%APPDATA%\Claude\claude_desktop_config.json`。
- 配置写法：粘贴 [第 0 节](#0-先准备) 的通用 JSON（已有 `mcpServers` 就把 `kingdee-ai-suite` 那一段并进去）。
- 完全退出 Claude Desktop（托盘里也要退出）再打开，工具菜单里能看到 `kd_*` 工具。

**Claude Code（命令行）**

```powershell
claude mcp add kingdee-ai-suite -s user -e PYTHONIOENCODING=utf-8 -- python "<MCP 安装目录>\run_server.py"
```

加完用 `claude mcp list` 确认 `kingdee-ai-suite` 已连接。

### 2.2 ChatGPT、Gemini、Meta AI（远程版本计划中）

**支持情况**：不能。这三家只接受公网可访问的 MCP 网址（SSE / Streamable HTTP），不能启动你电脑上的进程。远程版本发布后，配置方式会补在这里。

**配置位置（远程版本发布后）**：

- ChatGPT：设置 → Apps → 高级设置 → 开发者模式 → 创建应用，填远程 MCP 网址（各套餐可用范围以 OpenAI 说明为准）。
- Gemini：网页版 Connected Apps → 自定义应用，填公网 MCP 网址（待核实）。
- Meta AI：让助手搭建指向公网 HTTPS 地址的自定义连接器（待核实）。

**现在的替代方式**：

- 想用 GPT 模型：在 Cherry Studio 或 Chatbox 里配 OpenAI API Key，再启用本 MCP（见第 5 节）。
- 想用 Gemini 模型：Gemini CLI（见 [4.2](#42-gemini-cli)），或 Cherry Studio 配 Gemini API Key。
- Meta AI：在 Cherry Studio / Chatbox 里接入 Llama 系列模型。

### 2.3 Microsoft Copilot → VS Code GitHub Copilot

**支持情况**：消费版 Copilot 应用没查到自定义 MCP 入口；微软的 MCP 支持在开发者产品里，用 VS Code + GitHub Copilot 的 Agent 模式接入。

**配置位置**：命令面板 `Ctrl+Shift+P` →「MCP: Add Server」→「Command (stdio)」→ 命令填 `python "<MCP 安装目录>\run_server.py"` → 名字填 `kingdee-ai-suite`；或手写项目里的 `.vscode/mcp.json`。

**配置写法**：VS Code 的格式和其他客户端**不一样**——顶层键是 `servers`，并且要写 `type`：

```json
{
  "servers": {
    "kingdee-ai-suite": {
      "type": "stdio",
      "command": "python",
      "args": ["<MCP 安装目录>\\run_server.py"],
      "env": {"PYTHONIOENCODING": "utf-8"}
    }
  }
}
```

VS Code 新版文档把工作区 `.vscode/mcp.json` 标为「为兼容保留」，同样内容也可以放到用户配置（命令面板「MCP: Open User Configuration」）。在 Copilot Chat 的 **Agent 模式**下使用。

## 3. 国内平台

### 3.1 豆包电脑版

**支持情况**：能（仅电脑版；网页版和手机版不能添加本地连接器）。

**配置位置**：左侧菜单「技能 · 连接器 · 伙伴」→ 右上角「新建」→「新建自定义连接器」→ 传输类型从默认的 HTTP **切换成 STDIO**。

**配置写法**：

| 字段 | 填写 |
|---|---|
| 服务器名称 | `kingdee-ai-suite` |
| 命令 | `python` |
| 参数 | `<MCP 安装目录>\run_server.py` |
| 环境变量 | `PYTHONIOENCODING=utf-8` |

保存，确认右侧开关已打开，然后在新任务里选用这个连接器。

待核实：步骤来自第三方教程，菜单名称可能随版本变化。

### 3.2 千问办公（桌面端）

**支持情况**：普通千问应用暂不支持；阿里的**千问办公（QwenWork）**桌面客户端能接。

**配置位置**：扩展 → 连接器 → 添加自定义 MCP，类型选 **STDIO**。

**配置写法**：按第 0 节的表格逐项填，或直接粘贴通用 JSON。连接器默认关闭，保存后手动打开。

待核实：来自第三方资料。

### 3.3 DeepSeek

**支持情况**：官方应用暂不支持自定义 MCP。

**替代方式**：用 [Cherry Studio](#51-cherry-studio) 或 [Chatbox](#52-chatbox)，在模型设置里填 DeepSeek 的 API Key，再按第 5 节启用本 MCP。Cherry Studio 可直接「从 JSON 导入」：

```json
{
  "mcpServers": {
    "kingdee-ai-suite": {
      "command": "python",
      "args": ["<MCP 安装目录>\\run_server.py"],
      "env": {"PYTHONIOENCODING": "utf-8"}
    }
  }
}
```

### 3.4 腾讯元宝（WorkBuddy）

**支持情况**：元宝本身暂不支持自定义 MCP。

**替代方式一：腾讯 WorkBuddy 桌面端**（网页版不支持）

1. 连接 → 自定义连接器 → 配置 MCP，会打开 `%USERPROFILE%\.workbuddy\mcp.json`。
2. 粘贴第 0 节的通用 JSON 并保存。
3. 回到连接器列表，确认 `kingdee-ai-suite` 已启用。

待核实：入口名称和文件路径来自第三方资料。

**替代方式二**：Cherry Studio / Chatbox，配置同 [3.3](#33-deepseek)，模型选腾讯混元。

### 3.5 Kimi

**支持情况**：官方应用暂不支持自定义 MCP。

**替代方式**：Cherry Studio 或 Chatbox，模型服务里填 Moonshot（Kimi）的 API Key，MCP 配置同 [3.3](#33-deepseek)。

## 4. 开发者工具

### 4.1 Cursor

- 配置位置：全局 `%USERPROFILE%\.cursor\mcp.json`；只对某个项目时放项目根目录 `.cursor/mcp.json`。也可在 Cursor 设置 → MCP 里点添加，打开同一个文件。
- 配置写法：第 0 节的通用 JSON（与 `docs/cursor_mcp.example.json` 相同）。
- 保存后列表里显示绿点即可，在 Agent 模式下使用。

### 4.2 Gemini CLI

在 `%USERPROFILE%\.gemini\settings.json`（项目级：`.gemini/settings.json`）里加上通用 JSON 的 `mcpServers` 段，重启 Gemini CLI 后用 `/mcp` 查看状态。

## 5. 通用客户端

### 5.1 Cherry Studio

1. 设置 → MCP 服务器 → 添加服务器（也可以选「从 JSON 导入」，粘贴通用 JSON）。
2. 类型选 **STDIO**，名称 `kingdee-ai-suite`，命令 `python`，参数 `<MCP 安装目录>\run_server.py`，环境变量 `PYTHONIOENCODING=utf-8`。
3. 保存后打开开关；在对话输入框下方的 MCP 按钮里勾选 `kingdee-ai-suite` 才会生效。
4. 模型可以选 DeepSeek、Kimi、千问、混元、OpenAI、Gemini 等任意一家，在设置 → 模型服务里填对应的 API Key。

### 5.2 Chatbox

1. 需要 1.14 或更高版本。设置 → MCP → 添加服务器 → 自定义。
2. 名称 `kingdee-ai-suite`，命令 `python "<MCP 安装目录>\run_server.py"`，环境变量 `PYTHONIOENCODING=utf-8`。
3. 保存并启用，在对话里打开 MCP 工具即可。模型同样可以选任意厂商。

## 6. 连接金蝶 ERP 与首次只读实测

只用知识工具（实施地图、SOP、踩坑库）不需要任何账号。做 ERP 只读实测前：

1. 管理员在金蝶准备好：
   - 【开放服务云】→【OpenAPI】→【第三方应用】新增，认证方式 AccessToken，记下「系统编码」和「AccessToken 认证密钥」。
   - 专用只读账号（不要用 administrator），只给 DEMO 组织查询权限；应用开了代理用户控制的话，把这个账号加进去。
   - 要查的单据 OpenAPI 已发布并授权给该应用。
   - 数据中心 ID（accountId）。
2. 打开配置向导，二选一：
   - 在 AI 对话里说「打开金蝶配置向导」，AI 会调用 `kd_setup`，浏览器自动打开本机配置页；
   - 或双击 `scripts\setup.cmd`（macOS / Linux：`scripts/setup.sh`；没有浏览器时：`python run_server.py --setup-cli`）。

   在页面「金蝶连接」里点编辑，填金蝶地址、数据中心 ID、应用系统编码、认证密钥、代理用户、允许的组织（如 `DEMO`），点保存。保存后页面自动测试一次连接。

   - **只填一次**：配置存在 `%USERPROFILE%\.jishutech\mcp.json`，密钥存进 Windows 凭据管理器（macOS 钥匙串），所有 AI 客户端共用。
   - 配置页只监听 `127.0.0.1`，链接带一次性令牌，30 分钟无操作自动关闭；测试连接连续失败 3 次会暂停 10 分钟，避免账号被锁。
   - 不要把密钥发到 AI 对话里，在配置页里自己填。
   - 喜欢用环境变量的，`scripts\set_env.ps1` 仍可用；环境变量优先于配置向导，配置页会标出被覆盖的项。

3. **不用重启**：保存后下一次调用工具就按新配置连接。只有打开「开放写工具」时需要重启客户端，写工具才会出现在工具列表里。
4. 双击 `scripts\doctor.cmd`，看到「结论：可以使用」即可。ERP 变量未齐只是 ⚠️，不影响知识工具。
5. 知识库不在默认位置时，设置环境变量 `KDMCP_KNOWLEDGE_ROOT=<知识库文件夹路径>`。
6. 要连金蝶 ERP 时，按 [第 6 节](#6-连接金蝶-erp-与首次只读实测) 运行 `scripts\set_env.ps1` 设置环境变量。**连接地址、账号、密钥只存在 Windows 用户环境变量里，不要贴进任何平台的配置界面或聊天框。** 客户端配置里只需要下面这一组值，ERP 变量会从用户环境自动继承。

所有支持本地 MCP 的平台，填的都是同一组值：

| 项 | 值 |
|---|---|
| 名称 | `kingdee-ai-suite` |
| 类型 | `stdio`（有的界面叫「本地」「命令行」「STDIO」） |
| 命令 | `python`（找不到时填 Python 的完整路径，如 `C:\DEMO\Python312\python.exe`） |
| 参数 | `<MCP 安装目录>\run_server.py`（只有这一个） |
| 环境变量 | `PYTHONIOENCODING=utf-8`（防中文乱码） |

通用 JSON（多数客户端的 `mcpServers` 格式，与 `docs/claude_desktop_config.example.json` 相同）：

```json
{
  "mcpServers": {
    "kingdee-ai-suite": {
      "command": "python",
      "args": ["<MCP 安装目录>\\run_server.py"],
      "env": {"PYTHONIOENCODING": "utf-8"}
    }
  }
}
```

> Windows 路径在 JSON 里要写成双反斜杠 `\\`，或者改用正斜杠，如 `C:/DEMO/kingdee-ai-suite-mcp/run_server.py`。

## 1. 总览

### 中国前 5（按月活排序）

| # | 平台 | 月活 | 能否接入本 MCP | 在哪里配置 / 替代方式 |
|---|---|---|---|---|
| 1 | 豆包 | 约 3.82 亿 | **能**（电脑版，本地 STDIO） | 技能 · 连接器 · 伙伴 → 新建自定义连接器，见 [3.1](#31-豆包电脑版) |
| 2 | 千问 | 约 1.67 亿 | 千问应用：暂不支持；**千问办公**桌面端：能 | 见 [3.2](#32-千问办公桌面端) |
| 3 | DeepSeek | 第 3 名 | 暂不支持 | 官方应用没有自定义 MCP 入口；改用 Cherry Studio 或 Chatbox 接入 DeepSeek 模型，见 [3.3](#33-deepseek) |
| 4 | 腾讯元宝 | 约 8870 万 | 暂不支持 | 改用腾讯 **WorkBuddy** 桌面端，或 Cherry Studio / Chatbox，见 [3.4](#34-腾讯元宝workbuddy) |
| 5 | Kimi | 约 5000 万 | 暂不支持 | 改用 Cherry Studio 或 Chatbox 接入 Kimi 模型，见 [3.5](#35-kimi) |

数据：QuestMobile，统计截至 2026 年 8 月底（经网易、知乎转载）。「暂不支持」= 截至核实日期没查到该应用能添加自定义 MCP 的官方说明。

### 美国前 5（按月活排序）

| # | 平台 | 月活（来源、日期） | 能否接入本 MCP | 在哪里配置 / 替代方式 |
|---|---|---|---|---|
| 1 | ChatGPT | 超 11 亿（Sensor Tower，2026-05） | 不能，**远程版本计划中** | 设置 → Apps → 高级设置 → 开发者模式，只能填远程 SSE / Streamable HTTP 网址；现在请改用 Cherry Studio / Chatbox（可选 OpenAI 模型） |
| 2 | Gemini | 超 10 亿（Google，2026-08） | 不能，**远程版本计划中** | 网页版只能填公网 MCP 网址；现在请改用 Gemini CLI，见 [2.2](#22-chatgptgeminimeta-ai远程版本计划中) |
| 3 | Meta AI | 约 10 亿（Meta，2025-05 最近一次公布） | 不能，**远程版本计划中** | 只能连公网 HTTPS 地址；现在请改用 Cherry Studio 或 Chatbox |
| 4 | Claude | 约 2.45 亿（Sensor Tower，2026-06） | **能**（Claude Desktop、Claude Code） | 见 [2.1](#21-claude-desktop--claude-code) |
| 5 | Microsoft Copilot | 约 1.5 亿（Microsoft，2026-01，含企业版） | 消费版暂不支持 | 改用 VS Code 里的 GitHub Copilot，见 [2.3](#23-microsoft-copilot--vs-code-github-copilot) |

### 其他常用客户端

| 平台 | 能否接入 | 说明 |
|---|---|---|
| Cherry Studio | **能** | 可接 DeepSeek、Kimi、千问、OpenAI、Gemini 等模型，见 [5.1](#51-cherry-studio) |
| Chatbox | **能**（1.14 及以上） | 见 [5.2](#52-chatbox) |
| Cursor | **能** | 见 [4.1](#41-cursor) |
| Gemini CLI | **能** | 见 [4.2](#42-gemini-cli) |

## 2. 美国平台

### 2.1 Claude Desktop / Claude Code

**支持情况**：能，本地 stdio。

**Claude Desktop**

- 配置位置：设置 → 开发者 → 编辑配置，打开 `%APPDATA%\Claude\claude_desktop_config.json`。
- 配置写法：粘贴 [第 0 节](#0-先准备) 的通用 JSON（已有 `mcpServers` 就把 `kingdee-ai-suite` 那一段并进去）。
- 完全退出 Claude Desktop（托盘里也要退出）再打开，工具菜单里能看到 `kd_*` 工具。

**Claude Code（命令行）**

```powershell
claude mcp add kingdee-ai-suite -s user -e PYTHONIOENCODING=utf-8 -- python "<MCP 安装目录>\run_server.py"
```

加完用 `claude mcp list` 确认 `kingdee-ai-suite` 已连接。

### 2.2 ChatGPT、Gemini、Meta AI（远程版本计划中）

**支持情况**：不能。这三家只接受公网可访问的 MCP 网址（SSE / Streamable HTTP），不能启动你电脑上的进程。远程版本发布后，配置方式会补在这里。

**配置位置（远程版本发布后）**：

- ChatGPT：设置 → Apps → 高级设置 → 开发者模式 → 创建应用，填远程 MCP 网址（各套餐可用范围以 OpenAI 说明为准）。
- Gemini：网页版 Connected Apps → 自定义应用，填公网 MCP 网址（待核实）。
- Meta AI：让助手搭建指向公网 HTTPS 地址的自定义连接器（待核实）。

**现在的替代方式**：

- 想用 GPT 模型：在 Cherry Studio 或 Chatbox 里配 OpenAI API Key，再启用本 MCP（见第 5 节）。
- 想用 Gemini 模型：Gemini CLI（见 [4.2](#42-gemini-cli)），或 Cherry Studio 配 Gemini API Key。
- Meta AI：在 Cherry Studio / Chatbox 里接入 Llama 系列模型。

### 2.3 Microsoft Copilot → VS Code GitHub Copilot

**支持情况**：消费版 Copilot 应用没查到自定义 MCP 入口；微软的 MCP 支持在开发者产品里，用 VS Code + GitHub Copilot 的 Agent 模式接入。

**配置位置**：命令面板 `Ctrl+Shift+P` →「MCP: Add Server」→「Command (stdio)」→ 命令填 `python "<MCP 安装目录>\run_server.py"` → 名字填 `kingdee-ai-suite`；或手写项目里的 `.vscode/mcp.json`。

**配置写法**：VS Code 的格式和其他客户端**不一样**——顶层键是 `servers`，并且要写 `type`：

```json
{
  "servers": {
    "kingdee-ai-suite": {
      "type": "stdio",
      "command": "python",
      "args": ["<MCP 安装目录>\\run_server.py"],
      "env": {"PYTHONIOENCODING": "utf-8"}
    }
  }
}
```

VS Code 新版文档把工作区 `.vscode/mcp.json` 标为「为兼容保留」，同样内容也可以放到用户配置（命令面板「MCP: Open User Configuration」）。在 Copilot Chat 的 **Agent 模式**下使用。

## 3. 国内平台

### 3.1 豆包电脑版

**支持情况**：能（仅电脑版；网页版和手机版不能添加本地连接器）。

**配置位置**：左侧菜单「技能 · 连接器 · 伙伴」→ 右上角「新建」→「新建自定义连接器」→ 传输类型从默认的 HTTP **切换成 STDIO**。

**配置写法**：

| 字段 | 填写 |
|---|---|
| 服务器名称 | `kingdee-ai-suite` |
| 命令 | `python` |
| 参数 | `<MCP 安装目录>\run_server.py` |
| 环境变量 | `PYTHONIOENCODING=utf-8` |

保存，确认右侧开关已打开，然后在新任务里选用这个连接器。

待核实：步骤来自第三方教程，菜单名称可能随版本变化。

### 3.2 千问办公（桌面端）

**支持情况**：普通千问应用暂不支持；阿里的**千问办公（QwenWork）**桌面客户端能接。

**配置位置**：扩展 → 连接器 → 添加自定义 MCP，类型选 **STDIO**。

**配置写法**：按第 0 节的表格逐项填，或直接粘贴通用 JSON。连接器默认关闭，保存后手动打开。

待核实：来自第三方资料。

### 3.3 DeepSeek

**支持情况**：官方应用暂不支持自定义 MCP。

**替代方式**：用 [Cherry Studio](#51-cherry-studio) 或 [Chatbox](#52-chatbox)，在模型设置里填 DeepSeek 的 API Key，再按第 5 节启用本 MCP。Cherry Studio 可直接「从 JSON 导入」：

```json
{
  "mcpServers": {
    "kingdee-ai-suite": {
      "command": "python",
      "args": ["<MCP 安装目录>\\run_server.py"],
      "env": {"PYTHONIOENCODING": "utf-8"}
    }
  }
}
```

### 3.4 腾讯元宝（WorkBuddy）

**支持情况**：元宝本身暂不支持自定义 MCP。

**替代方式一：腾讯 WorkBuddy 桌面端**（网页版不支持）

1. 连接 → 自定义连接器 → 配置 MCP，会打开 `%USERPROFILE%\.workbuddy\mcp.json`。
2. 粘贴第 0 节的通用 JSON 并保存。
3. 回到连接器列表，确认 `kingdee-ai-suite` 已启用。

待核实：入口名称和文件路径来自第三方资料。

**替代方式二**：Cherry Studio / Chatbox，配置同 [3.3](#33-deepseek)，模型选腾讯混元。

### 3.5 Kimi

**支持情况**：官方应用暂不支持自定义 MCP。

**替代方式**：Cherry Studio 或 Chatbox，模型服务里填 Moonshot（Kimi）的 API Key，MCP 配置同 [3.3](#33-deepseek)。

## 4. 开发者工具

### 4.1 Cursor

- 配置位置：全局 `%USERPROFILE%\.cursor\mcp.json`；只对某个项目时放项目根目录 `.cursor/mcp.json`。也可在 Cursor 设置 → MCP 里点添加，打开同一个文件。
- 配置写法：第 0 节的通用 JSON（与 `docs/cursor_mcp.example.json` 相同）。
- 保存后列表里显示绿点即可，在 Agent 模式下使用。

### 4.2 Gemini CLI

在 `%USERPROFILE%\.gemini\settings.json`（项目级：`.gemini/settings.json`）里加上通用 JSON 的 `mcpServers` 段，重启 Gemini CLI 后用 `/mcp` 查看状态。

## 5. 通用客户端

### 5.1 Cherry Studio

1. 设置 → MCP 服务器 → 添加服务器（也可以选「从 JSON 导入」，粘贴通用 JSON）。
2. 类型选 **STDIO**，名称 `kingdee-ai-suite`，命令 `python`，参数 `<MCP 安装目录>\run_server.py`，环境变量 `PYTHONIOENCODING=utf-8`。
3. 保存后打开开关；在对话输入框下方的 MCP 按钮里勾选 `kingdee-ai-suite` 才会生效。
4. 模型可以选 DeepSeek、Kimi、千问、混元、OpenAI、Gemini 等任意一家，在设置 → 模型服务里填对应的 API Key。

### 5.2 Chatbox

1. 需要 1.14 或更高版本。设置 → MCP → 添加服务器 → 自定义。
2. 名称 `kingdee-ai-suite`，命令 `python "<MCP 安装目录>\run_server.py"`，环境变量 `PYTHONIOENCODING=utf-8`。
3. 保存并启用，在对话里打开 MCP 工具即可。模型同样可以选任意厂商。

## 6. 连接金蝶 ERP 与首次只读实测

只用知识工具（实施地图、SOP、踩坑库）不需要任何账号。做 ERP 只读实测前：

1. 管理员在金蝶准备好：
   - 【开放服务云】→【OpenAPI】→【第三方应用】新增，认证方式 AccessToken，记下「系统编码」和「AccessToken 认证密钥」。
   - 专用只读账号（不要用 administrator），只给 DEMO 组织查询权限；应用开了代理用户控制的话，把这个账号加进去。
   - 要查的单据 OpenAPI 已发布并授权给该应用。
   - 数据中心 ID（accountId）。
2. 运行 `powershell -ExecutionPolicy Bypass -File scripts\set_env.ps1`，按提示逐项输入（下表为占位示例）。密钥输入时不显示，只存进 Windows 用户环境变量，不落任何文件。

   | 变量 | 示例（占位） |
   |---|---|
   | `KDMCP_ALLOWED_ORGS` | `DEMO` |
   | `KDMCP_ENABLE_WRITE` | `0`（只读） |
   | `KDMCP_AISUITE_BASE_URL` | `https://<金蝶地址>/ierp` |
   | `KDMCP_AISUITE_ACCOUNT_ID` | `<数据中心 ID>` |
   | `KDMCP_AISUITE_CLIENT_ID` | `<第三方应用系统编码>` |
   | `KDMCP_AISUITE_CLIENT_SECRET` | `<AccessToken 认证密钥>`（输入不显示） |
   | `KDMCP_AISUITE_USERNAME` | `<专用只读账号>` |

3. **重启** AI 客户端和命令行窗口（环境变量重启后才生效）。
4. 双击 `scripts\doctor.cmd`，应看到「ERP 连接变量齐全」「网络可达」。
5. 双击 `scripts\first_test.cmd`（或带单号：`scripts\first_test.cmd --bill cas_paybill:PV-000001`）。
   - 只读，只查 `KDMCP_ALLOWED_ORGS` 内的组织；认证失败立刻停（不会因反复试密钥被锁）。
   - 结果在 `reports\first_test_时间.md`，另有 `reports\forms.suggested.json`（哪些表单已实测可用）。

## 7. 接入后的第一句话

| 想做什么 | 这样问 |
|---|---|
| 填写或修改连接 | 「打开金蝶配置向导」（会调 kd_setup） |
| 确认连接状态 | 「先看一下 kd_status」 |
| 开工前检查 | 「用 kd_preflight 看看 INIT.COSTING 开工前要注意什么」 |
| 报错怎么办 | 「这个报错怎么处理：<粘贴原文>」（会调 kd_pit_match） |
| 读 SOP 原文 | 「读 07 §10.4」 |
| 某条链有哪些节点 | 「采购链有哪些节点，DEMO 状态如何」 |
| 回读单据（接通 ERP 后） | 「回读付款单 PV-000001 的状态」 |
| 新坑登记 | 「这个报错没命中，帮我起草 PIT」（会调 kd_pit_draft） |

## 8. 排错

| 现象 | 处理 |
|---|---|
| 客户端里看不到工具 | ① 完全退出并**重启客户端**；② 检查 `python` 能否找到（找不到就把命令改成 Python 完整路径）和 `run_server.py` 路径是否正确；③ 双击 `scripts\doctor.cmd`，复制它最后打印的 command / args 填进配置 |
| 中文乱码 | 配置的 `env` 里加 `PYTHONIOENCODING=utf-8`（上面的示例都已带） |
| 知识工具返回空 | 知识库路径不对，设 `KDMCP_KNOWLEDGE_ROOT` |
| 「缺少环境变量」/「未设置 KDMCP_ALLOWED_ORGS」 | 还没填配置：让 AI 调用 `kd_setup`，或双击 `scripts\setup.cmd` |
| 「暂停认证 N 秒」 | 上次密钥错误，进程自我保护；核对密钥后重启客户端 |
| 404 Cannot found OpenAPI | app 段错或 API 未发布，看 first_test 报告的说明列 |
| 想单独看启动报错 | 命令行跑 `python "<MCP 安装目录>\run_server.py"`，正常会停在那里等输入，按 `Ctrl+C` 退出 |

调用日志在 `%USERPROFILE%\.kdmcp\logs`（已脱敏），`kd_usage_stats` 可汇总。

## 参考来源（访问日期均为 2026-12-01）

- 中国用户量：[QuestMobile 2026 年 8 月国产 AI 月活榜（网易转载）](https://www.163.com/dy/article/L7GIVDQ00553E2FB.html)、[知乎转载](https://zhuanlan.zhihu.com/p/2086029193742115216)
- 美国用户量：[Sensor Tower 数据（Trending Topics）](https://www.trendingtopics.eu/sensor-tower-claude-growth-chatgpt-gemini/)、[多家月活对比（Presenc，2026-05）](https://presenc.ai/research/ai-assistant-monthly-active-users-2026)、[ChatGPT / Claude / Gemini 用户量](https://aifundingtracker.com/chatgpt-vs-claude-vs-gemini/)
- [OpenAI：ChatGPT 开发者模式](https://developers.openai.com/api/docs/guides/developer-mode)、[OpenAI 帮助中心：Developer mode and MCP connectors](https://help.openai.com/en/articles/12584461-developer-mode-and-mcp-connectors)
- Gemini 自定义应用（第三方）：[Calmara MCP 兼容性表](https://calmara.app/mcp-compatibility)、[DocStash](https://docstash.ai/blog/gemini-custom-mcp-connectors)
- Meta AI 自定义连接器（第三方）：[Parallel：Meta Muse 自定义集成](https://parallel.ai/articles/meta-muse-custom-integrations)
- [VS Code：MCP 配置参考](https://code.visualstudio.com/docs/agents/reference/mcp-configuration)、[添加和管理 MCP 服务器](https://code.visualstudio.com/docs/agent-customization/mcp-servers)
- [Gemini CLI：MCP 服务器](https://www.geminicli.com/docs/tools/mcp-server)
- 豆包（第三方）：[金数据：豆包工作接入教程](https://jinshuju.net/agents/doubao-work)、[豆包工作帮助中心：使用插件](https://www.doubao.com/work/docs/zh-cn/articles/705018132598)
- 千问办公（第三方）：[千问办公连接器与 MCP](https://qwenwork.org/docs/features/connector-pages)
- WorkBuddy（第三方）：[PartnerBoost 接入说明](https://docs.partnerboost.com/ai-center/mcp/workbuddy-setup/)、[Atlas Cloud 实测](https://www.atlascloud.ai/zh/blog/tips/workbuddy-mcp)
- [Cherry Studio：配置和使用 MCP](https://docs.cherry-ai.com/advanced-basic/mcp/config)
- [Chatbox：MCP 指南](https://docs.chatboxai.app/guides/mcp)
