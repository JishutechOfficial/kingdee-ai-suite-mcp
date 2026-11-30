"""金蝶AI套件（苍穹）表单目录。

URL：POST {base}/kapi/v2/{app}/{form_id}/{op}
注意 app 不一定等于 form_id 前缀（bd_customer → basedata）。app 写错返回 404
"Cannot found OpenAPI(or disabled)"。

verified=False 的条目来自公开资料或命名惯例，还没在 DEMO 实测；首次实测后改成 True，
或在 KDMCP_AISUITE_FORMS_FILE 指向的本地 JSON 里覆盖（同 form_id 覆盖，新 form_id 追加）。
标准 OpenAPI 默认不一定发布，需在【开放服务云】→【OpenAPI】里确认已启用并授权给第三方应用。
"""
import json
from pathlib import Path

from ..base import FormInfo

_ORG_KEYS = ["org_number", "org.number", "purorg_number", "saleorg_number", "createorg_number",
             "useorg_number", "bizorg_number"]

BUILTIN = [
    FormInfo("sm_salorder", "销售订单", app="sm", aliases=["销售订单", "SO"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS,
             default_fields="billno,billstatus,bizdate,customer.number,customer.name,org.number,totalallamount",
             verified=False, note="路径 /kapi/v2/sm/sm_salorder/query 见公开资料，DEMO 待实测"),
    FormInfo("pm_purorderbill", "采购订单", app="pm", aliases=["采购订单", "PO"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS,
             default_fields="billno,billstatus,biztime,supplier.number,supplier.name,org.number,totalallamount",
             verified=False, note="路径 /kapi/v2/pm/pm_purorderbill/query 见公开资料，DEMO 待实测"),
    FormInfo("im_purinbill", "采购入库单", app="im", aliases=["采购入库单", "入库单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False),
    FormInfo("im_saloutbill", "销售出库单", app="im", aliases=["销售出库单", "出库单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False),
    FormInfo("im_mdc_mftmanuinbill", "完工入库单", app="im", aliases=["完工入库单", "生产入库单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="表单标识按命名惯例推测，实测前不可信"),
    FormInfo("pom_mftorder", "生产工单", app="pom", aliases=["生产工单", "工单", "MO"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False),
    FormInfo("ap_finapbill", "财务应付单", app="ap", aliases=["应付单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False),
    FormInfo("ar_finarbill", "财务应收单", app="ar", aliases=["应收单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False),
    FormInfo("cas_paybill", "付款单", app="cas", aliases=["付款单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False),
    FormInfo("cas_recbill", "收款单", app="cas", aliases=["收款单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False),
    FormInfo("gl_voucher", "总账凭证", app="gl", aliases=["凭证", "总账凭证", "voucher"], kind="voucher",
             status_field="billstatus", org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS,
             verified=False, note="凭证号字段可能是 vouchertype+billno，实测后修正"),
    FormInfo("bd_material", "物料", app="basedata", aliases=["物料", "material"], kind="basedata",
             number_field="number", status_field="status",
             org_filter="createorg.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False),
    FormInfo("bd_customer", "客户", app="basedata", aliases=["客户", "customer"], kind="basedata",
             number_field="number", status_field="status",
             org_filter="createorg.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="app=basedata（不是 bd）见公开资料"),
    FormInfo("bd_supplier", "供应商", app="basedata", aliases=["供应商", "supplier"], kind="basedata",
             number_field="number", status_field="status",
             org_filter="createorg.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False),
]


def load_forms(override_file: str | None = None) -> list:
    forms = {f.form_id: f for f in BUILTIN}
    if override_file:
        p = Path(override_file)
        if p.exists():
            for item in json.loads(p.read_text(encoding="utf-8")):
                base = forms.get(item["form_id"])
                merged = dict(base.__dict__) if base else {}
                merged.update(item)
                forms[item["form_id"]] = FormInfo(**merged)
    return list(forms.values())
