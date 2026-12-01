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
             verified=False, note="路径 /kapi/v2/pm/pm_purorderbill/query 见公开资料，DEMO 待实测；网页端 formId 已实测；变更走 业务操作→变更→保存/提交/审核→生效，未生效不能下推"),
    FormInfo("im_purinbill", "采购入库单", app="im", aliases=["采购入库单", "入库单", "采购退料单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测；采购退料单与入库单同一表单（业务类型=物料类采购退货，编号同一序列）"),
    FormInfo("im_saloutbill", "销售出库单", app="im", aliases=["销售出库单", "出库单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False),
    # 采购管理分支单据：form_id 已在 DEMO 网页端实测（/ierp/?formId=<id> 或 bos_list&billFormId=<id> 能打开），
    # OpenAPI 路径仍未实测，所以 verified=False。
    FormInfo("pm_requirapplybill", "需求申请单", app="pm", aliases=["需求申请单", "需求申请"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测；提交后可能进工作流，会审参与人为空时流程挂起、不能审核"),
    FormInfo("pm_purapplybill", "采购申请单", app="pm", aliases=["采购申请单", "采购申请", "PR"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测；变更单生效时反写上游，核准数量不能超过需求申请数量"),
    FormInfo("im_purreceivebill", "收料通知单", app="im", aliases=["收料通知单", "收料通知", "采购收料单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测（CGSL 前缀）；可下推来料检验单、采购入库单；勾来料检验需本组织有质检职能且物料组织公共信息勾了可质检"),
    FormInfo("pm_receiptnotice", "收货通知单", app="pm", aliases=["收货通知单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端能打开，但不是收料通知单（收料通知单是 im_purreceivebill），别混用"),
    FormInfo("qcp_incominginspct", "来料检验单", app="qcp", aliases=["来料检验单", "来料检验", "IQC"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测（LLJY 前缀）；由收料通知单下推；提交前必须填行上「质量判定」"),
    FormInfo("conm_purcontract", "采购合同", app="conm", aliases=["采购合同", "合同"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测；审核后还要 合同处理→合同生效；已关闭的合同不能再变更"),
    FormInfo("bd_inspect_cfg", "物料质检信息", app="basedata", aliases=["物料质检信息", "质检信息"], kind="basedata",
             number_field="number", status_field="status",
             org_filter="createorg.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测；集团管控，组织不在管控策略创建组织里时不能新增；手工新增时物料 F7 只列可质检物料，通常由物料组织公共信息勾可质检后自动生成"),
    FormInfo("bd_materialcommon", "物料组织公共信息", app="basedata", aliases=["物料组织公共信息", "组织公共信息"], kind="basedata",
             number_field="number", status_field="status",
             org_filter="createorg.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测；业务控制里的可采购/可库存/可质检等开关在这里改（先反审核）；别在物料上用快速修改，会把物料打回暂存"),
    FormInfo("bd_materialinventoryinfo", "物料库存信息", app="basedata", aliases=["物料库存信息", "库存信息"], kind="basedata",
             number_field="number", status_field="status",
             org_filter="createorg.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测；安全库存/最小库存在这里，按需采购按它算短缺"),
    # 库存管理分支单据：form_id 已在 DEMO 网页端实测（/ierp/?formId=<id> 打开或页面 DOM 读到），
    # OpenAPI 路径仍未实测，所以 verified=False。
    FormInfo("im_transapply", "调拨申请单", app="im", aliases=["调拨申请单", "调拨申请"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测；下推默认目标=分步调出单"),
    FormInfo("im_transoutbill", "分步调出单", app="im", aliases=["分步调出单", "调出单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测；下推默认目标是其他出库单，要手动改成分步调入单"),
    FormInfo("im_transinbill", "分步调入单", app="im", aliases=["分步调入单", "调入单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测"),
    FormInfo("im_outapplybill", "出库申请单", app="im", aliases=["出库申请单", "出库申请"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="formId 从网页 DOM 读到；提交要求领用部门或客户至少一个"),
    FormInfo("im_otheroutbill", "其他出库单", app="im", aliases=["其他出库单", "杂发"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="formId 从网页 DOM 读到"),
    FormInfo("im_adjustbill", "形态转换单", app="im", aliases=["形态转换单", "库存状态转换"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="formId 从网页 DOM 读到；默认业务类型=库存状态转换"),
    FormInfo("im_assembbill", "组装单", app="im", aliases=["组装单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="formId 从网页 DOM 读到；可直接用生产 BOM 展开"),
    FormInfo("im_disassemblebill", "拆卸单", app="im", aliases=["拆卸单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="formId 从网页 DOM 读到"),
    FormInfo("im_oeminbill", "受托加工材料入库单", app="im", aliases=["受托加工材料入库单", "受托入库"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="formId 从网页 DOM 读到；退料单与入库单共用编号序列，推断共用表单，未实测"),
    # 销售管理分支单据：form_id 已在 DEMO 网页端实测，OpenAPI 路径仍未实测，所以 verified=False。
    # 销售订单（sm_salorder）、销售出库单（im_saloutbill）见上方条目。
    FormInfo("sm_simulatequote", "模拟报价单", app="sm", aliases=["模拟报价单", "模拟报价"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测；列表没有新增，只能走 销售管理→模拟报价向导（第 2 步先点「缺省方案」才能下一步）；"
                  "生成后点「重算」汇总 BOM 价格再保存/提交/审核；下推默认目标=销售报价单"),
    FormInfo("sm_quotationbill", "销售报价单", app="sm", aliases=["销售报价单", "报价单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测；下推默认目标=销售合同"),
    FormInfo("conm_salcontract", "销售合同", app="conm", aliases=["销售合同"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测；「合同名称」必填且默认为空；审核后还要 合同处理→合同生效 才能变更或下推；"
                  "下推默认目标不是销售订单，要手动选；下推报「网络互斥失败」时先关掉打开源单/变更单的页签"),
    FormInfo("conm_xsalcontract", "销售合同变更单", app="conm", aliases=["销售合同变更单", "合同变更单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测；业务操作→变更 自动生成暂存变更单→保存→提交（变更原因在提交时校验）→审核→生效；"
                  "生效后无法撤回，属高风险；变更后的数量会带到下游订单（销售订单变更同样套路）"),
    FormInfo("im_salreceiptbill", "销售签收单", app="im", aliases=["销售签收单", "签收单"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测；由销售出库单「整单签收」生成，整单签收只对单据类型=销售交货在途单（库存事务=销售交货在途）有效；"
                  "在途单要填入库仓库，审核→交货确认→整单签收"),
    FormInfo("sm_returnapply", "销售退货申请单", app="sm", aliases=["销售退货申请单", "退货申请单", "退货申请"],
             org_filter="org.number = '{org}'", org_row_keys=_ORG_KEYS, verified=False,
             note="网页端 formId 已实测；从原销售出库单下推（自动匹配规则，数量默认整单退）；"
                  "再下推时目标选销售出库单（im_saloutbill），生成的就是销售退货单，仓库和出库库存类型取原出库单"),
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
