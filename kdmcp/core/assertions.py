"""声明式检查与验收断言（借鉴 KingdeeMCP evals：回读断言，避免“看起来完成但没落库”）。

断言格式：
  {"desc": "...", "form": "pm_purorderbill", "filter": "billno = 'X'", "fields": "...",
   "exact_count": 1 | "min_count": 1 | "max_count": 0,
   "equals": {"billstatus": "C"},      # 所有命中行都要满足
   "first_equals": {"totalallamount": 250}}
"""


def _get(row, key):
    cur = row
    for part in key.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, dict) and key in cur:
            return cur[key]
        else:
            return None
    return cur


def _eq(a, b):
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return str(a) == str(b)


def evaluate(assertion, rows):
    n = len(rows)
    fails = []
    if "exact_count" in assertion and n != assertion["exact_count"]:
        fails.append(f"条数 {n} ≠ {assertion['exact_count']}")
    if "min_count" in assertion and n < assertion["min_count"]:
        fails.append(f"条数 {n} < {assertion['min_count']}")
    if "max_count" in assertion and n > assertion["max_count"]:
        fails.append(f"条数 {n} > {assertion['max_count']}")
    for k, v in (assertion.get("equals") or {}).items():
        bad = [_get(r, k) for r in rows if not _eq(_get(r, k), v)]
        if bad:
            fails.append(f"{k} 期望 {v}，有 {len(bad)} 行不符（如 {bad[0]}）")
    for k, v in (assertion.get("first_equals") or {}).items():
        got = _get(rows[0], k) if rows else None
        if not _eq(got, v):
            fails.append(f"首行 {k} = {got}，期望 {v}")
    return {"desc": assertion.get("desc"), "passed": not fails, "count": n, "failures": fails}
