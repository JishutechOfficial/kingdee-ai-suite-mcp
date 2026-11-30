# 贡献指南

感谢你参与完善 Kingdee AI Suite MCP。最有价值的贡献，是把你在测试环境中实际遇到并验证过的经验，整理成 AI 可以检索、可以照做、可以自行验收的形式。

## 可以贡献什么

| 类型 | 位置 | 说明 |
|---|---|---|
| 踩坑条目（PIT） | 知识库 `04_踩坑库/`（可用 `kd_pit_draft` 起草） | 必须包含 `error_signature`（报错原文特征）与 `next_step`（可执行的下一步），并写明判定规则 |
| 接口报错签名 | `kdmcp/adapters/aisuite/errors.py` 的 `PATTERNS` | 产品接口层的通用报错 → 原因与处置 |
| 表单目录 | `kdmcp/adapters/aisuite/forms.py` 的 `BUILTIN` | 表单标识、字段、组织字段；在测试环境实测通过后才可标记 `verified=True` |
| 回读检查 / 验收用例 | `data/checks.json`、`evals/` | 每个实施节点至少一条回读检查，每条业务链至少一个验收用例 |
| 产品线适配器 | `kdmcp/adapters/<id>/` | 实现 `ProductAdapter` 接口（`describe / forms / ping / query`，写操作另实现 `operate`），在 `adapters/__init__.py` 的 `REGISTRY` 登记 |

## 数据脱敏（必须遵守）

- 示例与测试中的组织编码一律使用 `DEMO`；单号使用 `PO-001`、`PV-000001` 等占位。
- 不得包含任何真实客户名称、工厂名、人名、手机号、邮箱、IP、域名、端口、账号、密钥、令牌或 Cookie。
- 截图须打码，并去掉水印和浏览器地址栏。
- 不得粘贴金蝶受版权保护的手册、课件、视频原文，请用自己的语言描述步骤与原因。
- 本机脱敏映射表（`redact.json`）只存放在本机，绝不提交。

不符合以上要求的 PR 不会被合并。

## 提交前自检

```powershell
python -m unittest discover -s tests
python -m kdmcp --selftest
```

测试必须全部通过。修改通用层（`kdmcp/core/`）或工具层（`kdmcp/server.py`）时，请在 `tests/` 中补充相应测试。

## 代码约定

- 保持零依赖：只使用 Python 标准库，兼容 Python 3.10+。
- 新增工具需标注风险等级（只读 / 低 / 中 / 高）；高风险操作不得由 MCP 执行。
- 任何写操作都必须有回读断言，失败即停并返回 `halted_at`。

## PR 流程

1. 新建分支：`pit/<简述>`、`form/<表单>`、`fix/<简述>` 或 `adapter/<产品线>`。
2. 使用清晰的中文或英文说明改动内容与验证方式。
3. 附上脱敏后的验证证据（如工具返回的状态与回读结果）。
4. 维护者复核后合并。

提交即表示你同意你的贡献以本项目的 [MIT 许可](LICENSE) 发布，并确认其中不包含你无权公开的内容。
