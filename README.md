# Kingdee AI Suite MCP（kingdee-ai-suite-mcp）

让 Claude、Cursor 及其他支持 MCP 的 AI 客户端，**安全地**查询与核验金蝶AI套件 / 星空旗舰版（苍穹平台）的实施数据：按实施地图推进节点，把报错原文匹配到已知踩坑（PIT）并给出处置步骤。

> 非官方项目，与金蝶软件（中国）有限公司无隶属或合作关系，见 [NOTICE.md](NOTICE.md)。写操作默认关闭，仅建议在测试环境使用。

当前版本：**v1.0.0**

## 项目目的

ERP 实施交付中，顾问每天反复做三件事：确认当前该做哪个节点、核对系统里的数据是否到位、遇到报错时查找原因与解法。这些经验通常散落在个人笔记和项目群里，难以复用，也难以交给 AI 安全地执行。

本项目把实施方法论（实施地图、SOP、踩坑库）与金蝶AI套件的只读开放接口封装为一组标准 MCP 工具，使 AI 能够在明确的安全边界内辅助实施交付：先查依赖与风险，再按步骤执行，最后以系统回读结果作为完成依据。

## 三条底线

- **默认只读，安全优先**：写工具默认隐藏；即使开启，也只允许白名单内的低风险操作。删除、结束初始化、结账/反结账、修改预置模板、核算范围、跨组织等高风险操作，MCP 永远不执行，必须由负责人人工确认后在界面操作。
- **回读为证**：每个单据步骤按「动作 → 期望状态 → 回读判据」三段式执行。保存成功不等于完成，只有回读到期望状态才算完成；链式操作失败即停，返回卡住的步骤（`halted_at`）。
- **客户信息不出本机**：知识库原文保留在本机；每条返回消息发出前，按本机映射表把客户名、人名、真实单号替换为代号（如 `DEMO`），映射表本身不进入仓库。

## 特点

- **零依赖**：仅使用 Python 标准库（3.10+），无需 pip 安装，Windows 本地、内网、客户电脑均可运行。
- **知识驱动**：内置实施地图（9 个阶段、43 个节点）、SOP 章节检索、踩坑库（PIT）与同根因族；报错原文自动匹配并给出置信度与下一步。
- **组织边界**：ERP 查询自动附加组织过滤，并对结果行二次校验，只返回 `KDMCP_ALLOWED_ORGS` 内的数据。
- **可演进**：未命中的报错可一键起草 PIT 草稿；调用日志统计各工具失败率，为下一版本排定优先级。
- **离线可测**：自带假苍穹服务与 stdio 协议测试，不连接任何真实系统即可完成回归。

## 架构

采用「通用工具层 + 产品线适配器」结构。通用工具层（知识、风险、组织边界、断言、审计、脱敏）与具体产品无关；ERP 访问全部经由适配器接口完成。

```
kdmcp/
  mcp_stdio.py      MCP 协议（stdio JSON-RPC 2.0）
  server.py         工具注册与实现
  core/             通用层：knowledge 知识库 / risk 风险分级 / guard 组织边界
                    assertions 断言 / audit 调用日志 / redact 出口脱敏
  adapters/
    base.py         ProductAdapter 接口
    aisuite/        金蝶AI套件适配器（已实现）
    k3cloud/        K/3 Cloud 适配器（扩展点占位）
data/               地图节点 → 回读检查
evals/              验收用例样例
tests/              离线测试
```

扩展其他金蝶产品线（如云星辰、EAS、K/3 Cloud）时，只需新增 `adapters/<id>/` 并在注册表登记，通用工具无需修改。

## 工具一览

默认可见 23 个工具，另有 1 个写工具默认隐藏。

| 组 | 工具 | 作用 | 连接 ERP | 风险 |
|---|---|---|---|---|
| 系统 | `kd_setup` | 在浏览器打开本机配置向导，由用户本人填写连接与安全边界 | 否 | 只读 |
| 系统 | `kd_status` | 产品线、允许组织、写开关、知识库与脱敏状态（不含密钥） | 否 | 只读 |
| 知识 | `kd_preflight` | 节点开工前检查：依赖、不可逆警告、PIT 判定规则、SOP 位置、风险等级 | 否 | 只读 |
| 知识 | `kd_map_overview` / `kd_map_node` / `kd_map_next` / `kd_map_chain` | 实施地图：阶段总览、节点详情、可开工节点、按业务链列节点 | 否 | 只读 |
| 知识 | `kd_sop_read` | 按引用读取 SOP 章节原文 | 否 | 只读 |
| 知识 | `kd_pit_list` / `kd_pit_get` / `kd_family_get` / `kd_search` | 踩坑库筛选、读取、同根因族、全文检索 | 否 | 只读 |
| 知识 | `kd_pit_match` | 报错原文 → 接口报错签名 + PIT 匹配，给出置信度与下一步 | 否 | 只读 |
| 知识 | `kd_risk_classify` / `kd_plan_steps` | 操作风险定级；单据操作链三段式步骤 | 否 | 只读 |
| 演进 | `kd_pit_draft` / `kd_usage_stats` | 起草 PIT 草稿（不改正式库）；调用日志统计 | 否 | 只读 |
| ERP 只读 | `kd_form_catalog` / `kd_ping` | 表单目录；认证连通性测试 | 是 | 只读 |
| ERP 只读 | `kd_query` / `kd_get_bill` | 按组织查询；按单号回读 | 是 | 只读 |
| ERP 只读 | `kd_check_node` / `kd_verify_case` | 节点回读检查；验收用例断言 | 是 | 只读 |
| 写（默认隐藏） | `kd_bill_operate` | save → submit → audit，逐步回读，失败即停 | 是 | 低风险，需显式开启 |

## 快速开始

无需 pip 安装。完整说明见 **[docs/INSTALL.md](docs/INSTALL.md)**：中美用户量前 5 的 AI 平台（豆包、千问、DeepSeek、腾讯元宝、Kimi；ChatGPT、Gemini、Meta AI、Claude、Microsoft Copilot）逐个写明能否接入、在哪里配置、怎么写，不支持的给出替代方式（Cherry Studio、Chatbox、WorkBuddy、VS Code 等）；另含金蝶 ERP 首次只读实测步骤与排错。

```powershell
python -m unittest discover -s tests      # 离线测试，不连接任何系统
python -m kdmcp --selftest                # 自检：知识库加载与连接配置（不打印密钥）
```

各 MCP 客户端的启动命令统一为：`python "<仓库路径>\run_server.py"`。配置样例见 `docs/claude_desktop_config.example.json` 与 `docs/cursor_mcp.example.json`。

连接金蝶AI套件前，需要管理员在开放服务云中新建第三方应用并创建专用只读账号，详见安装文档。

**填写连接信息：用配置向导，只填一次。** 接入客户端后，对 AI 说「打开金蝶配置向导」，AI 会调用 `kd_setup`，在你的浏览器里打开本机配置页（也可以双击 `scripts\setup.cmd`，macOS / Linux 运行 `scripts/setup.sh`）。填好金蝶地址、数据中心 ID、认证信息和允许的组织，点保存，页面会自动测试一次连接。

- 配置存在 `~/.jishutech/mcp.json`，密钥存进系统凭据管理器（Windows 凭据管理器 / macOS 钥匙串），Claude、Cursor、Cherry Studio 等所有客户端里的这个 MCP 都读同一份，换客户端不用再填。
- 保存后下一次调用工具就生效，不用重启客户端。
- 写工具默认关闭；配置页里的「开放写工具」打开后，需要重启客户端才会在工具列表里出现。
- 环境变量（`KDMCP_*`、`scripts\set_env.ps1`）仍然可用，优先级高于配置向导；配置页会标出哪些项被环境变量覆盖。
- 页面打不开时用命令行版：`python run_server.py --setup-cli`；查看状态：`python run_server.py --setup --status`。

**远程使用**：除本机 stdio 外也可以用 HTTP 方式运行（`--http`），部署到能访问金蝶的机器上，手机、网页版 Claude 也能连。见 **[docs/REMOTE.md](docs/REMOTE.md)**。

## 安全与隐私

| 规则 | 实现方式 |
|---|---|
| 凭据不落文件 | 密钥存进系统凭据管理器（配置向导）或本机环境变量，不写入代码、日志、知识库；配置向导只监听 127.0.0.1，链接带一次性令牌，30 分钟无操作自动关闭 |
| 组织边界 | 只查询 `KDMCP_ALLOWED_ORGS` 内的组织；为空时拒绝一切 ERP 调用 |
| 写闸门 | `KDMCP_ENABLE_WRITE=1` 才显示写工具；`KDMCP_MAX_RISK` 默认 low；高风险操作一律拒绝 |
| 出口脱敏 | 按 `~/.kdmcp/redact.json` 映射表替换所有返回内容；格式见 `redact.example.json` |
| 留痕 | 每次调用写入本机调用日志（参数已脱敏） |

发现安全问题请按 [SECURITY.md](SECURITY.md) 私密报告，不要公开提交 issue。

## 路线图

| 阶段 | 内容 |
|---|---|
| 当前 v1.0.0 | MVP：知识工具、只读 OpenAPI、写闸门、PIT 草稿、调用统计、出口脱敏 |
| 近期 | 首次只读实测；修正认证字段与表单目录；补齐回读检查覆盖 |
| 中期 | 接入交付原型检查表；项目复盘；首个低风险写候选单据；远程版本（Streamable HTTP） |
| 远期 | 稳定只读 + 少量低风险写；第二条产品线适配器 |

演进机制见 [docs/演进路线.md](docs/演进路线.md)，任务进展见 [GitHub Project](https://github.com/users/JishutechOfficial/projects/1)。

## 贡献

欢迎贡献踩坑条目（PIT）、接口报错签名、表单目录与产品线适配器。提交前请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)：所有示例一律使用 `DEMO` 等占位，不得包含客户数据或密钥。

## 致谢

部分设计思路（错误模式库、单据状态机、风险标注、回读断言、会话重登）参考了 [WaHaiLong/KingdeeMCP](https://github.com/WaHaiLong/KingdeeMCP)；本项目未复制其代码，二者对接的产品线不同。

## 许可

[MIT](LICENSE) © 2026 JishuTech

「金蝶」「Kingdee」「金蝶AI套件」「星空」「苍穹」等为其各自权利人的商标，本项目仅用于说明兼容对象。
