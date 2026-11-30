"""K/3 Cloud（云星空标准/企业版）适配器占位。

只说明扩展点，不实现。接入时参照：/k3cloud/ 下 BOS WebAPI，
登录 ValidateUser / LoginByAppSecret，查询 ExecuteBillQuery，写入 Save/Submit/Audit。
不要复制第三方 KingdeeMCP 代码（只借鉴设计）。
"""
from ..base import FormInfo, NotConfigured, ProductAdapter


class K3CloudAdapter(ProductAdapter):
    product_id = "k3cloud"
    product_name = "金蝶云星空（K/3 Cloud）"
    STATUS_NAMES = {"Z": "暂存", "A": "创建", "B": "审核中", "C": "已审核", "D": "重新审核"}
    OP_EXPECTED_STATUS = {"save": "A", "submit": "B", "audit": "C", "unaudit": "D"}

    def describe(self):
        return {"product": self.product_id, "name": self.product_name, "implemented": False}

    def forms(self):
        return [
            FormInfo("SAL_SaleOrder", "销售订单", aliases=["销售订单"], number_field="FBillNo",
                     status_field="FDocumentStatus", note="占位，未实现"),
        ]

    def ping(self):
        raise NotConfigured("K/3 Cloud 适配器尚未实现（仅占位）")

    def query(self, form, filter="", fields="", page_no=1, page_size=20, data=None):
        raise NotConfigured("K/3 Cloud 适配器尚未实现（仅占位）")
