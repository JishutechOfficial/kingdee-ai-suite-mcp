"""首次只读实测（一键）。只查询，不写；只查 KDMCP_ALLOWED_ORGS 内的组织。
用法：python scripts/first_readonly_test.py [--bill 表单:单号 ...] [--page-size 1]
例：  python scripts/first_readonly_test.py --bill cas_paybill:PV-000001

步骤：
  1. 取令牌（只试一次；失败立刻停，防止密钥错误锁定）
  2. 表单目录逐个 query 1 行：记录成功/失败、报错提示、返回字段名、是否带组织字段、状态码
  3. （可选）按单号回读指定单据
  4. 跑 data/checks.json 里的全部节点检查
  5. 写报告 reports/first_test_时间.md 和建议的表单目录覆盖文件 reports/forms.suggested.json
报告只记字段名、条数、状态码和样例单号，不记金额等业务明细，不记任何密钥。"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from kdmcp.adapters import AdapterError  # noqa: E402
from kdmcp.config import load_config  # noqa: E402
from kdmcp.server import App  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bill", action="append", default=[], help="表单:单号，可多次")
    ap.add_argument("--page-size", type=int, default=1)
    ap.add_argument("--out", default=str(ROOT / "reports"))
    a = ap.parse_args()

    cfg = load_config()
    if cfg.enable_write:
        print("❌ 首次实测要求只读：请先把 KDMCP_ENABLE_WRITE 设为 0")
        return 2
    app = App(cfg)
    if not app.adapter:
        print(f"❌ 适配器加载失败：{app.adapter_error}")
        return 2
    d = app.adapter.describe()
    if d.get("missing_settings"):
        print("❌ 缺少环境变量：" + ", ".join(d["missing_settings"]) + "\n   先运行 scripts\\set_env.ps1，再运行 scripts\\doctor.cmd")
        return 2
    if not cfg.allowed_orgs:
        print("❌ 未设置 KDMCP_ALLOWED_ORGS（如 DEMO）")
        return 2
    org = cfg.allowed_orgs[0]
    started = datetime.now()
    rep = [f"# 首次只读实测报告（{started:%Y-%m-%d %H:%M}）", "",
           f"- 产品线：{d['name']}", f"- 地址：{d['base_url']}", f"- 认证：{d['auth_mode']}，账号 {d['username']}",
           f"- 组织：{org}", "- 性质：只读，未做任何写入", ""]

    # 1 认证
    print("1/4 取令牌 …")
    try:
        app.adapter.ping()
        print("   ✅ 成功")
        rep += ["## 1. 认证", "", "✅ 取令牌成功", ""]
    except AdapterError as e:
        info = app.explain_error(e)
        print(f"   ❌ {e}\n   提示：{info.get('hint')}")
        rep += ["## 1. 认证", "", f"❌ {e}", "", f"提示：{info.get('hint')}", "",
                "认证失败后已停止，未继续尝试（连续错 5 次会锁 180 秒）。"]
        _write(a.out, started, rep, None)
        return 1

    # 2 表单探测
    print("2/4 逐个表单查询 1 行 …")
    rep += ["## 2. 表单探测", "", "| 表单 | 中文名 | 结果 | 行数 | 组织字段 | 状态值 | 样例单号 | 说明 |", "|---|---|---|---|---|---|---|---|"]
    suggested, field_dump = [], {}
    for f in app.adapter.forms():
        try:
            rows, res, warn = app._scoped_query(f, org, "", "", 1, a.page_size)
            keys = sorted(rows[0].keys()) if rows else []
            orgk = [k for k in keys if "org" in k.lower() and "number" in k.lower()]
            stv = rows[0].get(f.status_field) if rows else None
            num = rows[0].get(f.number_field) if rows else None
            field_dump[f.form_id] = keys
            rep.append(f"| {f.form_id} | {f.name} | ✅ | {len(rows)} | {', '.join(orgk) or '无'} | {stv or ''} | {num or ''} | {'；'.join(warn)} |")
            sug = {"form_id": f.form_id, "verified": True}
            if orgk:
                sug["org_row_keys"] = orgk
            suggested.append(sug)
            print(f"   ✅ {f.form_id:22s} {len(rows)} 行")
        except AdapterError as e:
            info = app.explain_error(e)
            rep.append(f"| {f.form_id} | {f.name} | ❌ | | | | | {str(e)[:80]}；{info.get('hint') or ''} |")
            print(f"   ❌ {f.form_id:22s} {str(e)[:70]}")

    # 3 单据回读
    print("3/4 按单号回读 …")
    rep += ["", "## 3. 按单号回读", ""]
    if not a.bill:
        rep.append("（未指定 --bill）")
    for b in a.bill:
        form, _, num = b.partition(":")
        try:
            r = app.t_get_bill(form, num, org)
            msg = f"{'✅ 找到' if r.get('found') else '⚠️ 没找到'} {form} {num}，状态 {r.get('status_name')}"
        except AdapterError as e:
            msg = f"❌ {form} {num}：{e}"
        rep.append(f"- {msg}")
        print("   " + msg)

    # 4 节点检查
    print("4/4 节点回读检查 …")
    rep += ["", "## 4. 节点回读检查（data/checks.json）", "", "| 节点 | 检查 | 结果 | 条数 | 说明 |", "|---|---|---|---|---|"]
    for node in sorted({c["node"] for c in app.checks}):
        r = app.t_check_node(node, org)
        for c in r.get("checks", []):
            err = c.get("error")
            why = "；".join(c.get("failures") or []) or (err.get("error", "") if isinstance(err, dict) else "")
            rep.append(f"| {node} | {c.get('desc')} | {'✅' if c.get('passed') else '❌'} | {c.get('count', '')} | {str(why)[:80]} |")
    rep += ["", "## 下一步", "",
            "1. 把 reports/forms.suggested.json 里确认无误的条目合并进本地表单覆盖文件（KDMCP_AISUITE_FORMS_FILE），或交给维护者改 forms.py 的 verified。",
            "2. ❌ 的表单：按说明列核对 app 段 / 是否在【开放服务云】→【OpenAPI】发布并授权给第三方应用。",
            "3. 组织字段名和状态值与假设不同的，修正 org_filter / status_field 后重跑本脚本。"]
    path = _write(a.out, started, rep, {"suggested_overrides": suggested, "fields_seen": field_dump})
    print(f"\n报告：{path}")
    return 0


def _write(out_dir, started, lines, extra):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    p = out / f"first_test_{started:%Y%m%d_%H%M}.md"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if extra:
        (out / "forms.suggested.json").write_text(json.dumps(extra["suggested_overrides"], ensure_ascii=False, indent=1), encoding="utf-8")
        (out / "fields_seen.json").write_text(json.dumps(extra["fields_seen"], ensure_ascii=False, indent=1), encoding="utf-8")
    return p


if __name__ == "__main__":
    sys.exit(main())
