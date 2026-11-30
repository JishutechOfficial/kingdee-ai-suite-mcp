"""产品线适配器注册表。"""
from .base import AdapterError, FormInfo, NotConfigured, ProductAdapter, QueryResult


def _aisuite(env):
    from .aisuite import AISuiteAdapter
    return AISuiteAdapter(env)


def _k3cloud(env):
    from .k3cloud import K3CloudAdapter
    return K3CloudAdapter(env)


REGISTRY = {
    # id: (工厂, 说明, 是否已实现)
    "aisuite": (_aisuite, "金蝶AI套件 / Kingdee AI Suite / 星空旗舰版（苍穹，/ierp/ + /kapi/）", True),
    "k3cloud": (_k3cloud, "金蝶云星空 标准/企业版（K/3 Cloud，/k3cloud/ BOS WebAPI）占位", False),
    # 预留："jdy" 云星辰、"eas" EAS Cloud、"cosmic" 苍穹自建应用
}


def create_adapter(product: str, env: dict) -> ProductAdapter:
    if product not in REGISTRY:
        raise NotConfigured(f"未知产品线 {product}，可选：{', '.join(REGISTRY)}")
    return REGISTRY[product][0](env)


def list_products():
    return [{"id": k, "name": v[1], "implemented": v[2]} for k, v in REGISTRY.items()]
