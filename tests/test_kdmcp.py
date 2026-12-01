"""离线测试：知识层 + 用本地假苍穹服务测适配器、组织闸门、写闸门、MCP 协议。
运行：python -m unittest discover -s tests -v
知识库路径用 KDMCP_TEST_KNOWLEDGE_ROOT（没有就跳过知识层用例）。
"""
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kdmcp.config import load_config  # noqa: E402
from kdmcp.server import App, build_server  # noqa: E402

KROOT = os.environ.get("KDMCP_TEST_KNOWLEDGE_ROOT", "")

ROWS = {
    "pm_purorderbill": [
        {"billno": "PO-001", "billstatus": "C", "org_number": "DEMO", "totalallamount": 250},
        {"billno": "PO-002", "billstatus": "A", "org_number": "DEMO", "totalallamount": 100},
        {"billno": "PO-999", "billstatus": "C", "org_number": "DEMO2", "totalallamount": 1},
    ],
}


class FakeCosmic(BaseHTTPRequestHandler):
    tokens_issued = 0
    expire_next = False
    calls = []

    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        FakeCosmic.calls.append((self.path, body, dict(self.headers)))
        if self.path == "/ierp/kapi/oauth2/getToken":
            if body.get("client_secret") != "s3cret":
                return self._send(200, {"status": False, "errorCode": "401",
                                        "message": "第三方应用（client_id）或AccessToken密钥（client_secret）不正确, 第 1 次密钥验证失败"})
            for k in ("client_id", "username", "accountId", "nonce", "timestamp"):
                assert body.get(k), k
            FakeCosmic.tokens_issued += 1
            return self._send(200, {"status": True, "data": {"access_token": f"tok{FakeCosmic.tokens_issued}"}})
        tok = self.headers.get("access_token")
        if not tok or FakeCosmic.expire_next:
            FakeCosmic.expire_next = False
            return self._send(401, {"status": False, "message": "未经授权的访问"})
        parts = self.path.split("/")  # /ierp/kapi/v2/{app}/{form}/{op}
        app_, form, op = parts[4], parts[5], parts[6]
        if form not in ROWS or (form == "pm_purorderbill" and app_ != "pm"):
            return self._send(404, {"status": False, "message": "Cannot found OpenAPI(or disabled)"})
        if op == "query":
            if "data" not in body:
                return self._send(400, {"status": False, "message": "请求参数没有 data 数据。"})
            flt = body.get("filter", "")
            rows = ROWS[form]
            # 极简过滤：只认 org 和 billno / billstatus 等值
            import re
            for fld, val in re.findall(r"(\w+(?:\.\w+)?) = '([^']*)'", flt):
                key = "org_number" if fld == "org.number" else fld
                rows = [r for r in rows if str(r.get(key)) == val]
            if FakeCosmic.ignore_filter:
                rows = ROWS[form]
            return self._send(200, {"status": True, "errorCode": "0",
                                    "data": {"rows": rows, "pageNo": 1, "pageSize": 20, "lastPage": True}})
        if op in ("save", "submit", "audit"):
            num = (body["data"].get("billno") if op == "save" else body["data"]["numbers"][0])
            target = {"save": "A", "submit": "B", "audit": "C"}[op]
            if op == "save":
                ROWS[form].append({"billno": num, "billstatus": "A", "org_number": "DEMO"})
            else:
                for r in ROWS[form]:
                    if r["billno"] == num:
                        r["billstatus"] = target if num != "PO-STUCK" or op != "audit" else "B"
            return self._send(200, {"status": True, "data": {"billno": num}})
        return self._send(404, {"status": False, "message": "Cannot found OpenAPI(or disabled)"})


FakeCosmic.ignore_filter = False


def make_env(port, **over):
    env = {
        "KDMCP_PRODUCT": "aisuite",
        "KDMCP_KNOWLEDGE_ROOT": KROOT,
        "KDMCP_ALLOWED_ORGS": "DEMO",
        "KDMCP_LOG_DIR": tempfile.mkdtemp(),
        "KDMCP_AISUITE_BASE_URL": f"http://127.0.0.1:{port}/ierp",
        "KDMCP_AISUITE_ACCOUNT_ID": "acct1",
        "KDMCP_AISUITE_CLIENT_ID": "kdmcp_ro",
        "KDMCP_AISUITE_CLIENT_SECRET": "s3cret",
        "KDMCP_AISUITE_USERNAME": "kdmcp_reader",
        "KDMCP_AISUITE_NO_PROXY": "1",
    }
    env.update(over)
    return env


def call(app, name, **args):
    r = app.registry.call(name, args)
    return json.loads(r["content"][0]["text"]), r["isError"]


class AdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = HTTPServer(("127.0.0.1", 0), FakeCosmic)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def setUp(self):
        FakeCosmic.calls.clear()
        FakeCosmic.ignore_filter = False

    def app(self, **over):
        return App(load_config(make_env(self.port, **over)))

    def test_ping_and_no_secret_leak(self):
        a = self.app()
        out, err = call(a, "kd_ping")
        self.assertFalse(err, out)
        st, _ = call(a, "kd_status")
        self.assertNotIn("s3cret", json.dumps(st))
        self.assertNotIn("tok", json.dumps(st["adapter"].get("last_auth_error") or ""))
        logs = "".join(p.read_text(encoding="utf-8") for p in Path(a.cfg.log_dir).glob("*.jsonl"))
        self.assertNotIn("s3cret", logs)

    def test_query_scoped_to_org(self):
        a = self.app()
        out, err = call(a, "kd_query", form="采购订单")
        self.assertFalse(err, out)
        self.assertEqual({r["org_number"] for r in out["rows"]}, {"DEMO"})
        path, body, headers = [c for c in FakeCosmic.calls if c[0].endswith("/query")][0]
        self.assertEqual(path, "/ierp/kapi/v2/pm/pm_purorderbill/query")
        self.assertIn("org.number = 'DEMO'", body["filter"])
        self.assertIn("data", body)

    def test_rows_from_other_org_dropped_when_filter_ignored(self):
        FakeCosmic.ignore_filter = True
        a = self.app()
        out, _ = call(a, "kd_query", form="pm_purorderbill")
        self.assertTrue(all(r["org_number"] == "DEMO" for r in out["rows"]))
        self.assertTrue(out["warnings"])

    def test_other_org_refused(self):
        a = self.app()
        out, err = call(a, "kd_query", form="pm_purorderbill", org="DEMO2")
        self.assertTrue(err)
        self.assertFalse([c for c in FakeCosmic.calls if c[0].endswith("/query")])

    def test_no_allowed_orgs_refuses(self):
        a = self.app(KDMCP_ALLOWED_ORGS="")
        out, err = call(a, "kd_query", form="pm_purorderbill")
        self.assertTrue(err)
        self.assertIn("KDMCP_ALLOWED_ORGS", out["error"])

    def test_token_expiry_relogin(self):
        a = self.app()
        call(a, "kd_query", form="pm_purorderbill")
        before = FakeCosmic.tokens_issued
        FakeCosmic.expire_next = True
        out, err = call(a, "kd_query", form="pm_purorderbill")
        self.assertFalse(err, out)
        self.assertEqual(FakeCosmic.tokens_issued, before + 1)

    def test_bad_secret_blocks_retry(self):
        a = self.app(KDMCP_AISUITE_CLIENT_SECRET="wrong")
        out, err = call(a, "kd_ping")
        self.assertTrue(err)
        n = len([c for c in FakeCosmic.calls if "getToken" in c[0]])
        out2, err2 = call(a, "kd_ping")
        self.assertTrue(err2)
        self.assertIn("暂停认证", out2["error"])
        self.assertEqual(n, len([c for c in FakeCosmic.calls if "getToken" in c[0]]))

    def test_get_bill_and_check(self):
        a = self.app()
        out, err = call(a, "kd_get_bill", form="pm_purorderbill", number="PO-001")
        self.assertTrue(out["found"])
        self.assertEqual(out["status_name"], "已审核")
        out, err = call(a, "kd_verify_case", case={"id": "t", "org": "DEMO", "assertions": [
            {"desc": "已审核 1 张", "form": "pm_purorderbill", "filter": "billstatus = 'C'", "exact_count": 1},
            {"desc": "金额", "form": "pm_purorderbill", "filter": "billno = 'PO-001'", "first_equals": {"totalallamount": 250}}]})
        self.assertTrue(out["passed"], out)

    def test_write_hidden_and_refused_by_default(self):
        a = self.app()
        self.assertNotIn("kd_bill_operate", [t.name for t in a.registry.visible_tools()])
        out, err = call(a, "kd_bill_operate", form="pm_purorderbill", ops=["audit"], number="PO-002")
        self.assertTrue(err)

    def test_write_chain_and_gates(self):
        a = self.app(KDMCP_ENABLE_WRITE="1")
        self.assertIn("kd_bill_operate", [t.name for t in a.registry.visible_tools()])
        out, err = call(a, "kd_bill_operate", form="pm_purorderbill", ops=["delete"], number="PO-002")
        self.assertTrue(err)
        self.assertIn("高风险", out["error"])
        out, err = call(a, "kd_bill_operate", form="pm_purorderbill", ops=["unaudit"], number="PO-001")
        self.assertTrue(err)  # medium 超过默认 max_risk=low
        out, err = call(a, "kd_bill_operate", form="pm_purorderbill", ops=["save"],
                        payload={"billno": "PO-X", "org": {"number": "DEMO2"}})
        self.assertIn("跨组织", out["error"])
        out, err = call(a, "kd_bill_operate", form="pm_purorderbill", ops=["audit"], number="PO-999")
        self.assertIn("找不到", out["error"])
        out, err = call(a, "kd_bill_operate", form="pm_purorderbill", ops=["save", "submit", "audit"],
                        payload={"billno": "PO-NEW", "org": {"number": "DEMO"}})
        self.assertFalse(err, out)
        self.assertEqual([s["readback"]["status"] for s in out["completed"]], ["A", "B", "C"])
        ROWS["pm_purorderbill"].append({"billno": "PO-STUCK", "billstatus": "A", "org_number": "DEMO"})
        out, err = call(a, "kd_bill_operate", form="pm_purorderbill", ops=["submit", "audit"], number="PO-STUCK")
        self.assertEqual(out["halted_at"], "audit")

    def test_404_hint(self):
        a = self.app(KDMCP_AISUITE_FORMS_FILE=self._forms_file())
        out, err = call(a, "kd_query", form="pm_purorderbill")
        self.assertTrue(err)
        self.assertIn("app", out["hint"])

    def _forms_file(self):
        f = Path(tempfile.mkdtemp()) / "forms.json"
        f.write_text(json.dumps([{"form_id": "pm_purorderbill", "app": "wrong"}]), encoding="utf-8")
        return str(f)


@unittest.skipUnless(KROOT and Path(KROOT).exists(), "需要 KDMCP_TEST_KNOWLEDGE_ROOT")
class KnowledgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = App(load_config({"KDMCP_KNOWLEDGE_ROOT": KROOT, "KDMCP_LOG_DIR": tempfile.mkdtemp()}))

    def test_loaded(self):
        st = self.a.knowledge.stats()
        self.assertEqual(st["nodes"], 43)
        self.assertGreaterEqual(st["pits"], 157)
        self.assertFalse(st["load_errors"])

    def test_pit_match(self):
        out, _ = call(self.a, "kd_pit_match", error_text="获取单据的可用模板为空")
        self.assertEqual(out["pit_matches"][0]["pit_id"], "PIT-066")
        out, _ = call(self.a, "kd_pit_match", error_text="当前单据已在其他页签中打开")
        self.assertIn("F-LOCK", [f["id"] for f in out["pit_matches"][0]["families"]])

    def test_node_and_next(self):
        out, _ = call(self.a, "kd_map_node", code="FIN.VOUCHER.RULES")
        self.assertIn("PIT-072", out["pits"])
        out, _ = call(self.a, "kd_map_next", done_codes=[])
        self.assertTrue(any(n["code"] == "COMMON.ENV.CHECK" for n in out["ready"]))

    def test_sop_refs_all_resolve(self):
        refs = set()
        for n in self.a.knowledge.nodes.values():
            refs.update(n.get("sop", []))
        bad = [r for r in refs if "error" in self.a.knowledge.sop_read(r, 0)]
        self.assertEqual(bad, [])

    def test_preflight_irreversible(self):
        out, _ = call(self.a, "kd_preflight", code="INIT.COSTING")
        self.assertTrue(out["irreversible"])
        self.assertTrue(out["pit_rules"])
        self.assertTrue(all(s["found"] for s in out["sop_refs"]))

    def test_pit_list_and_chain(self):
        out, _ = call(self.a, "kd_pit_list", family="F-TPL")
        self.assertGreaterEqual(out["total"], 10)
        out, _ = call(self.a, "kd_map_chain", chain="采购")
        self.assertTrue(any(n["code"] == "PUR.CHAIN" for n in out["nodes"]))

    def test_bad_args_readable(self):
        out, err = call(self.a, "kd_map_node", wrong=1)
        self.assertTrue(err)
        self.assertIn("expected_params", out)

    def test_risk(self):
        out, _ = call(self.a, "kd_risk_classify", description="启用存货核算")
        self.assertEqual(out["tier"], "high")
        out, _ = call(self.a, "kd_risk_classify", op="save")
        self.assertEqual(out["tier"], "low")


class EvolutionTests(unittest.TestCase):
    def test_draft_and_stats(self):
        logd = tempfile.mkdtemp()
        dd = tempfile.mkdtemp()
        a = App(load_config({"KDMCP_KNOWLEDGE_ROOT": KROOT, "KDMCP_LOG_DIR": logd, "KDMCP_PIT_DRAFT_DIR": dd}))
        out, err = call(a, "kd_pit_draft", title="测试新坑", error_text="某个从没见过的报错 XYZ-123",
                        next_step="先截图再查", map_nodes=["PUR.CHAIN"])
        self.assertFalse(err, out)
        self.assertTrue(out["drafted"])
        text = Path(out["file"]).read_text(encoding="utf-8")
        self.assertIn("pit_status: draft", text)
        self.assertIn("error_signature", text)
        call(a, "kd_risk_classify", op="save")
        st, _ = call(a, "kd_usage_stats")
        self.assertGreaterEqual(st["total_calls"], 2)
        self.assertEqual(st["open_pit_drafts"], 1)

    @unittest.skipUnless(KROOT and Path(KROOT).exists(), "需要 KDMCP_TEST_KNOWLEDGE_ROOT")
    def test_draft_refused_when_known(self):
        a = App(load_config({"KDMCP_KNOWLEDGE_ROOT": KROOT, "KDMCP_LOG_DIR": tempfile.mkdtemp(),
                             "KDMCP_PIT_DRAFT_DIR": tempfile.mkdtemp()}))
        out, _ = call(a, "kd_pit_draft", title="x", error_text="获取单据的可用模板为空", next_step="y")
        self.assertFalse(out["drafted"])


class ProtocolTests(unittest.TestCase):
    def test_stdio_roundtrip(self):
        srv = build_server(load_config({"KDMCP_LOG_DIR": tempfile.mkdtemp(), "KDMCP_NO_AUTODETECT": "1"}))
        msgs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "kd_risk_classify", "arguments": {"op": "delete"}}},
            {"jsonrpc": "2.0", "id": 4, "method": "nope"},
        ]
        inp = io.StringIO("\n".join(json.dumps(m, ensure_ascii=False) for m in msgs) + "\n")
        out = io.StringIO()
        srv.serve_stdio(inp, out)
        replies = [json.loads(l) for l in out.getvalue().splitlines()]
        self.assertEqual([r["id"] for r in replies], [1, 2, 3, 4])
        self.assertEqual(replies[0]["result"]["protocolVersion"], "2025-06-18")
        names = [t["name"] for t in replies[1]["result"]["tools"]]
        self.assertIn("kd_pit_match", names)
        self.assertNotIn("kd_bill_operate", names)
        self.assertIn('"high"', replies[2]["result"]["content"][0]["text"])
        self.assertEqual(replies[3]["error"]["code"], -32601)


class RedactionTests(unittest.TestCase):
    """出口脱敏：映射表里的原词不得出现在任何工具输出里。用虚构名，不写真实客户。"""
    SECRET = ["ACME_VN", "acmevn", "某某虚构科技", "李四", "PV-209901-123456"]

    def _app(self, kroot=""):
        d = tempfile.mkdtemp()
        rf = Path(d) / "redact.json"
        rf.write_text(json.dumps({"rules": [
            {"find": "ACME_VN", "replace": "DEMO"},
            {"find": "acme[_ ]?vn", "replace": "DEMO", "regex": True},
            {"find": "某某虚构科技", "replace": "客户B"},
            {"find": r"PV-\d{6}-\d{6}", "replace": "PV-000001", "regex": True},
        ]}, ensure_ascii=False), encoding="utf-8")
        env = {"KDMCP_LOG_DIR": d, "KDMCP_REDACT_FILE": str(rf), "KDMCP_REDACT": "李四=负责人",
               "KDMCP_ALLOWED_ORGS": "ACME_VN", "KDMCP_PIT_DRAFT_DIR": d}
        if kroot:
            env["KDMCP_KNOWLEDGE_ROOT"] = kroot
        else:
            env["KDMCP_NO_AUTODETECT"] = "1"
        return App(load_config(env))

    def assertClean(self, text):
        for w in self.SECRET:
            self.assertNotIn(w.lower(), text.lower(), w)

    def test_status_and_errors_clean(self):
        a = self._app()
        st = a.registry.call("kd_status", {})["content"][0]["text"]
        self.assertClean(st)
        self.assertIn("DEMO", st)
        self.assertEqual(json.loads(st)["redaction"]["rules"], 5)
        bad = a.registry.call("kd_risk_classify", {"description": "ACME_VN 李四 删除 PV-209901-123456 某某虚构科技 acme vn",
                                                  "nope": 1})["content"][0]["text"]
        self.assertClean(bad)
        self.assertClean(json.dumps(a.selftest(), ensure_ascii=False))

    def test_restore_inputs(self):
        a = self._app()
        self.assertEqual(a.redactor.restore({"org": "DEMO", "x": ["客户B", 1]}),
                         {"org": "ACME_VN", "x": ["某某虚构科技", 1]})
        self.assertEqual(a.redactor.apply({"acme_vn_status": "ACME_VN 李四"}), {"DEMO_status": "DEMO 负责人"})

    def test_stdio_outbound_clean(self):
        a = self._app()
        from kdmcp.server import Server
        srv = Server(a)
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "kd_status", "arguments": {}}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                 "params": {"name": "kd_pit_match", "arguments": {"error_text": "ACME_VN 李四 报错"}}}]
        out = io.StringIO()
        srv.serve_stdio(io.StringIO("\n".join(json.dumps(m, ensure_ascii=False) for m in msgs) + "\n"), out)
        self.assertEqual(len(out.getvalue().splitlines()), 2)
        self.assertClean(out.getvalue())

    @unittest.skipUnless(KROOT and Path(KROOT).exists(), "需要 KDMCP_TEST_KNOWLEDGE_ROOT")
    def test_knowledge_tools_clean(self):
        a = self._app(KROOT)
        for name, args in [("kd_map_overview", {}), ("kd_map_node", {"code": "FIN.VOUCHER.RULES"}),
                           ("kd_pit_list", {}), ("kd_map_chain", {"chain": "采购"})]:
            self.assertClean(a.registry.call(name, args)["content"][0]["text"])



class PitParsingTests(unittest.TestCase):
    """标题里的短界面名不能当报错签名；非数字编号（临时编号）也要正确取标题。"""

    def test_short_title_quotes_not_signatures(self):
        import tempfile
        from pathlib import Path as _P
        from kdmcp.core.knowledge import Knowledge
        with tempfile.TemporaryDirectory() as d:
            pit = _P(d) / "04_踩坑库" / "PIT"
            pit.mkdir(parents=True)
            (pit / "PIT-IV02_demo.md").write_text(
                "---\npit_id: PIT-IV02\npit_status: verified\n---\n"
                "# PIT-IV02　分步调出单下推的默认目标是「其他出库单」，不是「分步调入单」\n\n"
                "- 解法：下拉改成分步调入单再确定。\n", encoding="utf-8")
            (pit / "PIT-IV01_demo.md").write_text(
                "---\npit_id: PIT-IV01\npit_status: verified\n---\n"
                "# PIT-IV01　出库申请单提交报「领用部门和客户不能同时为空。」\n\n"
                "- 解法：表头领用部门选部门后重新提交。\n", encoding="utf-8")
            k = Knowledge(_P(d), None)
            self.assertEqual(k.pits["PIT-IV02"]["signatures"], [])
            self.assertFalse(k.pits["PIT-IV02"]["title"].startswith("#"))
            self.assertIn("领用部门和客户不能同时为空。", k.pits["PIT-IV01"]["signatures"])
            hits = k.match_error("采购订单下推其他出库单")
            self.assertFalse([h for h in hits if h.get("pit_id") == "PIT-IV02" and h.get("confidence") == "high"])
            hits = k.match_error("领用部门和客户不能同时为空。")
            self.assertEqual(hits[0]["pit_id"], "PIT-IV01")

    def test_inventory_forms_in_catalog(self):
        from kdmcp.adapters.aisuite.forms import load_forms
        ids = {f.form_id for f in load_forms()}
        for fid in ("im_transapply", "im_transoutbill", "im_transinbill", "im_outapplybill",
                    "im_otheroutbill", "im_adjustbill", "im_assembbill", "im_disassemblebill", "im_oeminbill"):
            self.assertIn(fid, ids)

    def test_sales_forms_in_catalog(self):
        from kdmcp.adapters.aisuite.forms import load_forms
        forms = {f.form_id: f for f in load_forms()}
        for fid in ("sm_simulatequote", "sm_quotationbill", "conm_salcontract", "conm_xsalcontract",
                    "sm_salorder", "im_saloutbill", "im_salreceiptbill", "sm_returnapply"):
            self.assertIn(fid, forms)
        from kdmcp.adapters.aisuite.forms import BUILTIN
        ids = [f.form_id for f in BUILTIN]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("模拟报价向导", forms["sm_simulatequote"].note)
        self.assertIn("合同生效", forms["conm_salcontract"].note)
        self.assertIn("交货在途", forms["im_salreceiptbill"].note)
        self.assertIn("im_saloutbill", forms["sm_returnapply"].note)

    def test_effective_is_high_risk(self):
        from kdmcp.core import risk
        for d in ("销售合同变更单生效", "合同生效"):
            self.assertEqual(risk.classify(description=d)["tier"], "high")
            self.assertFalse(risk.classify(description=d)["mcp_will_execute"])


if __name__ == "__main__":
    unittest.main()
