"""组织边界：所有 ERP 调用只能落在 KDMCP_ALLOWED_ORGS 之内。"""
import json


class OrgGuard:
    def __init__(self, allowed):
        self.allowed = [o for o in allowed if o]

    def require_configured(self):
        if not self.allowed:
            return "未设置 KDMCP_ALLOWED_ORGS，拒绝一切 ERP 调用（防止误读/误写其他组织）"
        return None

    def resolve_org(self, org):
        if not org:
            return self.allowed[0] if len(self.allowed) == 1 else None
        return org if org in self.allowed else None

    def scoped_filter(self, form, org, user_filter):
        """把组织过滤并进查询条件。表单没有 org_filter 时返回 None（只能靠结果行过滤）。"""
        if not form.org_filter:
            return user_filter, False
        of = form.org_filter.format(org=org.replace("'", "''"))
        return (f"({user_filter}) and {of}" if user_filter else of), True

    def filter_rows(self, form, rows):
        """结果行二次过滤：行里有组织编码字段且不在允许范围 → 丢弃。"""
        kept, dropped, unverifiable = [], 0, 0
        for r in rows:
            vals = self._org_values(form, r)
            if not vals:
                unverifiable += 1
                kept.append(r)
            elif any(v in self.allowed for v in vals):
                kept.append(r)
            else:
                dropped += 1
        return kept, dropped, unverifiable

    @staticmethod
    def _org_values(form, row):
        vals = []
        if not isinstance(row, dict):
            return vals
        for k in form.org_row_keys or []:
            cur = row
            for part in k.split("."):
                cur = cur.get(part) if isinstance(cur, dict) else None
            if isinstance(cur, str) and cur:
                vals.append(cur)
        if not vals:
            for k, v in row.items():
                if isinstance(v, str) and k.lower().endswith("org_number"):
                    vals.append(v)
        return vals

    def payload_orgs(self, payload):
        """从写入载荷里找组织编码（*org* 下的 number）。"""
        found = []

        def walk(o, path=""):
            if isinstance(o, dict):
                for k, v in o.items():
                    kp = f"{path}.{k}" if path else k
                    if "org" in k.lower() and isinstance(v, dict) and isinstance(v.get("number"), str):
                        found.append(v["number"])
                    elif "org" in k.lower() and k.lower().endswith("number") and isinstance(v, str):
                        found.append(v)
                    else:
                        walk(v, kp)
            elif isinstance(o, list):
                for x in o:
                    walk(x, path)
        walk(payload)
        return found
