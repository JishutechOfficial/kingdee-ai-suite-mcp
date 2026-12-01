"""交付知识层：实施地图 JSON、PIT 踩坑库、同根因族、SOP 全文检索。产品线无关。

数据来自「00 AI交付管理系统」文件夹（KDMCP_KNOWLEDGE_ROOT），只读。
"""
import json
import re
from pathlib import Path

_FM = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)
_TICK = re.compile(r"`([^`\n]{4,200})`")
_QUOTE = re.compile(r"[\"“「]([^\"”」\n]{4,80})[\"”」]")


def parse_frontmatter(text):
    m = _FM.match(text)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        if ":" not in line or line.startswith(" "):
            continue
        k, v = line.split(":", 1)
        v = v.strip()
        if v.startswith("[") and v.endswith("]"):
            v = [x.strip().strip("'\"") for x in v[1:-1].split(",") if x.strip()]
        else:
            v = v.strip("'\"")
        meta[k.strip()] = v
    return meta, text[m.end():]


def _bigrams(s):
    s = re.sub(r"[\s`'\"“”「」:：，,。.（）()\[\]【】→|*>-]+", "", s or "").lower()
    return {s[i:i + 2] for i in range(len(s) - 1)}


def _norm(s):
    return re.sub(r"[\s`'\"“”「」：:，,。.!！？?]+", "", s or "").lower()


class Knowledge:
    def __init__(self, root: Path | None, map_json: Path | None):
        self.root = Path(root) if root else None
        self.map_json = Path(map_json) if map_json else None
        self.map = {}
        self.nodes = {}
        self.pits = {}
        self.families = {}
        self.load_errors = []
        self._sop_cache = None
        self.reload()

    # ---------- 加载 ----------
    def reload(self):
        self.load_errors = []
        self.map, self.nodes, self.pits, self.families = {}, {}, {}, {}
        if self.map_json and self.map_json.exists():
            try:
                self.map = json.loads(self.map_json.read_text(encoding="utf-8"))
                for st in self.map.get("stages", []):
                    for n in st.get("nodes", []):
                        n = dict(n)
                        n["stage_name"] = st.get("name")
                        self.nodes[n["code"]] = n
                for f in self.map.get("families", []):
                    self.families[f["id"]] = dict(f)
                for pid, p in (self.map.get("pits") or {}).items():
                    self.pits[pid] = {"pit_id": pid, **p}
            except Exception as e:
                self.load_errors.append(f"地图 JSON 读取失败：{e}")
        elif self.map_json:
            self.load_errors.append(f"找不到地图 JSON：{self.map_json}")
        if not self.root:
            self.load_errors.append("未设置 KDMCP_KNOWLEDGE_ROOT（指向「00 AI交付管理系统」文件夹），知识类工具没有数据")
        if self.root:
            pit_dir = self.root / "04_踩坑库" / "PIT"
            if pit_dir.exists():
                for f in sorted(pit_dir.glob("PIT-*.md")):
                    try:
                        self._load_pit(f)
                    except Exception as e:
                        self.load_errors.append(f"{f.name}: {e}")
            else:
                self.load_errors.append(f"找不到 PIT 目录：{pit_dir}")
        self._sop_cache = None

    def _load_pit(self, path):
        text = path.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(text)
        pid = meta.get("pit_id") or path.name.split("_")[0]
        title = re.sub(r"^#\s*PIT-[A-Z]*\d+\s*", "", next((l for l in body.splitlines() if l.startswith("# ")), "")).strip()
        p = self.pits.setdefault(pid, {"pit_id": pid})
        sigs = meta.get("error_signature") or []
        if isinstance(sigs, str):
            sigs = [sigs]
        # 没有 error_signature 字段时，从「报错原文 / 报 / 提示」行和标题里的引用文本自动提取
        auto = []
        for line in body.splitlines():
            if any(k in line for k in ("报错", "原文", "提示", "报 ")):
                auto += _TICK.findall(line) + _QUOTE.findall(line)
        # 标题里的短引用多是界面名（单据名、按钮名），当签名会误报；只收 8 字以上的
        for t in (title, p.get("title") or ""):
            auto += [q for q in _QUOTE.findall(t) if len(_norm(q)) >= 8]
        signatures = list(p.get("signatures") or [])
        for s in list(sigs) + auto:
            s = s.strip()
            if len(_norm(s)) >= 4 and s not in signatures and not re.search(r"[A-Z]{2,}-\d{6}-\d+", s):
                signatures.append(s)  # 过滤掉带具体单号的条件原文
        next_step = meta.get("next_step") or self._extract_next_step(body)
        rule = self._extract_line(body, ("判定规则", "预防"))
        # 同一编号可能有多个文件（原文档里重号），合并而不是覆盖
        files = p.get("files") or []
        files.append(str(path))
        p.update({
            "title": p.get("title") or title,
            "status": p.get("status") or meta.get("pit_status"),
            "nodes": p.get("nodes") or meta.get("map_nodes") or [],
            "families": p.get("families") or meta.get("families") or [],
            "signatures": signatures,
            "signature_source": "frontmatter" if sigs else (p.get("signature_source") or "auto"),
            "next_step": p.get("next_step") or next_step,
            "rule": p.get("rule") or rule,
            "file": files[0],
            "files": files,
            "_body": ((p.get("_body") + "\n\n---\n\n") if p.get("_body") else "") + body,
            "_norm_body": ((p.get("_norm_body") or "") + _norm(body)),
        })

    @staticmethod
    def _extract_line(body, keys):
        for line in body.splitlines():
            l = line.strip()
            if l.startswith(("#", ">")):
                continue
            if any(k in l[:30] for k in keys):
                return re.sub(r"^[-*\s]+", "", l).replace("**", "").strip()[:400]
        return None

    @staticmethod
    def _extract_next_step(body):
        lines = [l for l in body.splitlines() if l.strip() and not l.lstrip().startswith(("#", ">"))]
        for key in ("✅ 解法", "解法", "判定规则", "处理", "绕过"):
            for i, line in enumerate(lines):
                if key in line[:40] and len(line) > 6:
                    txt = re.sub(r"^[-*\s]+", "", line).replace("**", "").strip()
                    j = i + 1
                    while len(txt) < 60 and j < len(lines) and lines[j].startswith(("  ", "\t")):
                        txt += " " + re.sub(r"^[-*\s]+", "", lines[j]).replace("**", "").strip()
                        j += 1
                    return txt[:400]
        return None

    def stats(self):
        st = {}
        for p in self.pits.values():
            st[p.get("status") or "unknown"] = st.get(p.get("status") or "unknown", 0) + 1
        return {"map_version": self.map.get("version"), "stages": len(self.map.get("stages", [])),
                "nodes": len(self.nodes), "pits": len(self.pits), "pit_status": st,
                "pits_with_file": sum(1 for p in self.pits.values() if p.get("file")),
                "families": len(self.families), "load_errors": self.load_errors[:10]}

    # ---------- 地图 ----------
    def stages(self):
        out = []
        for st in self.map.get("stages", []):
            out.append({"id": st.get("id"), "name": st.get("name"), "when": st.get("when"),
                        "nodes": [{"code": n["code"], "name": n["name"], "status": n.get("status"),
                                   "irreversible": n.get("irreversible")} for n in st.get("nodes", [])]})
        return out

    def node(self, code):
        n = self.nodes.get(code)
        if not n:
            cands = [c for c in self.nodes if code.lower() in c.lower() or code in self.nodes[c]["name"]]
            if len(cands) == 1:
                n = self.nodes[cands[0]]
            else:
                return {"error": f"找不到节点 {code}", "candidates": cands[:10]}
        out = {k: v for k, v in n.items()}
        out["pit_details"] = [self.pit_brief(pid) for pid in n.get("pits", [])]
        out["three_part"] = {"action": n.get("actions"), "expected_state": n.get("done_criteria"),
                             "readback": "回列表/报表核对 done_criteria；有 checks 定义时用 kd_check_node 自动回读"}
        return out

    def next_nodes(self, done_codes):
        done = set(done_codes or [])
        ready = []
        for code, n in self.nodes.items():
            if code in done:
                continue
            if all(d in done for d in n.get("depends_on", []) or []):
                ready.append({"code": code, "name": n["name"], "stage": n.get("stage"),
                              "irreversible": n.get("irreversible"), "depends_on": n.get("depends_on")})
        return ready

    # ---------- PIT ----------
    def pit_brief(self, pid):
        p = self.pits.get(pid, {"pit_id": pid})
        fam = [{"id": f, "rule": self.families.get(f, {}).get("rule")} for f in p.get("families", [])]
        return {"pit_id": pid, "title": p.get("title"), "status": p.get("status"),
                "nodes": p.get("nodes"), "families": fam, "rule": p.get("rule"),
                "next_step": p.get("next_step") or next((f"（族规则）{f['rule']}" for f in fam if f.get("rule")), None)}

    def pit(self, pid):
        pid = pid.upper().strip()
        if re.fullmatch(r"\d+", pid):
            pid = f"PIT-{int(pid):03d}"
        p = self.pits.get(pid)
        if not p:
            return {"error": f"找不到 {pid}"}
        out = self.pit_brief(pid)
        out["signatures"] = p.get("signatures")
        out["files"] = p.get("files")
        out["content"] = (p.get("_body") or "")[:6000]
        return out

    def family(self, fid):
        f = self.families.get(fid.upper())
        if not f:
            return {"error": f"找不到族 {fid}", "families": list(self.families)}
        return {**f, "pit_details": [self.pit_brief(p) for p in f.get("pits", [])]}

    def match_error(self, text, top=5):
        """报错原文 → PIT。签名子串命中为强匹配，否则按二元组相似度。"""
        if not text or not text.strip():
            return []
        tn = _norm(text)
        tb = _bigrams(text)
        scored = []
        for pid, p in self.pits.items():
            best, why = 0.0, None
            for s in p.get("signatures", []):
                sn = _norm(s)
                if sn and (sn in tn or (len(tn) >= 6 and tn in sn)):
                    sc = 0.9 + min(len(sn), 40) / 400
                    if sc > best:
                        best, why = sc, f"签名命中：{s}"
                else:
                    sb = _bigrams(s)
                    if sb and tb:
                        sc = len(sb & tb) / len(sb | tb) * 0.8
                        if sc > best:
                            best, why = sc, f"相似签名：{s}"
            if best < 0.85 and len(tn) >= 6 and tn in (p.get("_norm_body") or ""):
                best, why = 0.85, "报错原文出现在 PIT 正文"
            tb2 = _bigrams(p.get("title", ""))
            if tb2 and tb:
                sc = len(tb2 & tb) / len(tb2 | tb) * 0.6
                if sc > best:
                    best, why = sc, "标题相似"
            if best >= 0.15:
                if p.get("status") == "verified":
                    best += 0.02
                scored.append((best, pid, why))
        scored.sort(key=lambda x: -x[0])
        out = []
        for sc, pid, why in scored[:top]:
            b = self.pit_brief(pid)
            b.update({"score": round(sc, 3), "why": why,
                      "confidence": "high" if sc >= 0.85 else "medium" if sc >= 0.35 else "low"})
            out.append(b)
        return out

    def pit_list(self, status=None, family=None, node=None, keyword=None, limit=50):
        out = []
        for pid in sorted(self.pits):
            p = self.pits[pid]
            if status and p.get("status") != status:
                continue
            if family and family.upper() not in [f.upper() for f in p.get("families", [])]:
                continue
            if node and node not in (p.get("nodes") or []):
                continue
            if keyword and keyword not in (p.get("title") or "") + (p.get("_body") or ""):
                continue
            out.append({"pit_id": pid, "title": p.get("title"), "status": p.get("status"),
                        "nodes": p.get("nodes"), "families": p.get("families")})
        return {"total": len(out), "pits": out[:limit], "truncated": len(out) > limit}

    def chain(self, chain):
        names = self.map.get("chains", {})
        key = chain
        for k, v in names.items():
            if chain in (k, v):
                key = k
        nodes = [{"code": c, "name": n["name"], "stage": n.get("stage"), "status": n.get("status"),
                  "depends_on": n.get("depends_on"), "irreversible": n.get("irreversible")}
                 for c, n in self.nodes.items() if n.get("chain") == key]
        if not nodes:
            return {"error": f"没有业务链 {chain}", "chains": names}
        return {"chain": key, "name": names.get(key), "nodes": nodes}

    # ---------- SOP 引用解析 ----------
    _CN = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
           "十一": 11, "十二": 12, "十三": 13}

    def _sop_files(self, doc):
        if not self.root:
            return []
        base = self.root / "03_配置SOP"
        if doc == "07":
            return sorted((base / "07_新组织初始化SOP").glob("*.md"))
        if doc == "08":
            return sorted((base / "08_初始化配置全景清单").glob("*.md"))
        if doc == "09":
            return sorted(base.glob("09_*.md"))
        if doc == "11":
            return sorted(self.root.glob("08_客户项目档案/*/11_交接文档*.md"))
        if doc == "10":
            return []  # 10 = 踩坑库，用 kd_pit_get
        return sorted(self.root.glob(f"**/{doc}*.md"))[:20]

    def sop_read(self, ref, max_chars=6000):
        """解析地图里的 SOP 引用，如「07 §10.4」「07 §五」「07 步骤5.1」「11 §2」，返回对应章节原文。"""
        ref = (ref or "").strip()
        m = re.match(r"^(\d{2})\s*(.*)$", ref)
        if not m:
            return {"error": "引用格式应为「07 §10.4」「07 步骤5.1」「11 §2」这类", "ref": ref}
        doc, rest = m.group(1), m.group(2).strip()
        if doc == "10":
            return {"error": "10 是踩坑库，请用 kd_pit_get / kd_pit_list", "ref": ref}
        files = self._sop_files(doc)
        if not files:
            return {"error": f"找不到文档 {doc}（知识库根目录：{self.root}）", "ref": ref}
        sec = rest.split()[0] if rest else ""
        extra = rest[len(sec):].strip()
        pats = []
        if sec.startswith("§"):
            key = sec[1:]
            mm = re.match(r"^([\d.]+)\((.+)\)$", key)
            if mm:  # 如 8.1(4)
                key, extra = mm.group(1), (f"({mm.group(2)}) " + extra).strip()
            rev = {v: k for k, v in self._CN.items()}
            if key in self._CN:
                pats = [rf"^{key}[、.．\s]", rf"^{self._CN[key]}[、.．\s]"]
            else:
                pats = [rf"^{re.escape(key)}(?![\d.])", rf"^§\s*{re.escape(key)}(?![\d.])"]
                if key.isdigit() and int(key) in rev:
                    pats.append(rf"^{rev[int(key)]}、")
        elif sec.startswith("步骤"):
            pats = [rf"步骤\s*{re.escape(sec[2:])}(?![\d.])"]
        elif sec:
            pats = [re.escape(sec)]
        for f in files:
            _, body = parse_frontmatter(f.read_text(encoding="utf-8"))
            lines = body.splitlines()
            for i, line in enumerate(lines):
                if not line.startswith("#"):
                    continue
                level = len(line) - len(line.lstrip("#"))
                head = line.lstrip("# ").strip()
                if not pats or any(re.search(p, head) for p in pats):
                    out = [line]
                    for nxt in lines[i + 1:]:
                        if nxt.startswith("#") and (len(nxt) - len(nxt.lstrip("#"))) <= level:
                            break
                        out.append(nxt)
                    text = "\n".join(out)
                    return {"ref": ref, "file": str(f.relative_to(self.root)), "heading": head,
                            "note": f"引用里的「{extra}」是章节内的条目号，请在正文中定位" if extra else None,
                            "content": text[:max_chars], "truncated": len(text) > max_chars}
        return {"error": f"在文档 {doc} 里没找到章节「{sec}」", "ref": ref,
                "files": [str(f.relative_to(self.root)) for f in files]}

    def preflight(self, code, risk_fn=None):
        """节点开工前检查：依赖、不可逆警告、挂接 PIT 的判定规则、族规则、SOP 引用。"""
        n = self.node(code)
        if n.get("error"):
            return n
        rules = []
        for b in n["pit_details"]:
            r = b.get("rule") or b.get("next_step")
            if r:
                rules.append({"pit_id": b["pit_id"], "status": b.get("status"), "rule": r})
        fams = {}
        for b in n["pit_details"]:
            for f in b.get("families", []):
                fams[f["id"]] = f.get("rule")
        sops = []
        for ref in n.get("sop", []):
            r = self.sop_read(ref, max_chars=0)
            sops.append({"ref": ref, "heading": r.get("heading"), "file": r.get("file"), "found": "error" not in r})
        out = {
            "code": n["code"], "name": n["name"], "stage": n.get("stage"),
            "depends_on": n.get("depends_on"),
            "irreversible": n.get("irreversible"),
            "warning": "⛔ 不可逆节点：动手前必须由 负责人 确认，按 F-ORDER 先定再动" if n.get("irreversible") else None,
            "actions": n.get("actions"), "done_criteria": n.get("done_criteria"),
            "pit_rules": rules, "family_rules": [{"id": k, "rule": v} for k, v in fams.items()],
            "sop_refs": sops,
        }
        if risk_fn:
            out["risk"] = risk_fn(n.get("actions") or "")
        return out

    # ---------- 检索 ----------
    def _sop_sections(self):
        if self._sop_cache is not None:
            return self._sop_cache
        secs = []
        if self.root:
            for sub in ("03_配置SOP", "02_实施地图", "05_售前POC", "06_项目管理", "00_系统总览"):
                d = self.root / sub
                if not d.exists():
                    continue
                for f in d.rglob("*.md"):
                    try:
                        _, body = parse_frontmatter(f.read_text(encoding="utf-8"))
                    except Exception:
                        continue
                    head, buf = f.stem, []
                    for line in body.splitlines():
                        if line.startswith("#"):
                            if buf:
                                secs.append((str(f.relative_to(self.root)), head, "\n".join(buf)))
                            head, buf = line.lstrip("# ").strip(), []
                        else:
                            buf.append(line)
                    if buf:
                        secs.append((str(f.relative_to(self.root)), head, "\n".join(buf)))
        self._sop_cache = secs
        return secs

    def search(self, query, scope="all", top=8):
        terms = [t for t in re.split(r"\s+", query.strip()) if t]
        if not terms:
            return []
        res = []
        if scope in ("all", "sop"):
            for path, head, text in self._sop_sections():
                hay = head + "\n" + text
                sc = sum(hay.count(t) + 3 * head.count(t) for t in terms)
                if sc and all(t in hay for t in terms):
                    i = min(hay.find(t) for t in terms)
                    res.append((sc, {"type": "sop", "file": path, "section": head,
                                     "snippet": hay[max(0, i - 80): i + 320]}))
        if scope in ("all", "pit"):
            for pid, p in self.pits.items():
                hay = (p.get("title") or "") + "\n" + (p.get("_body") or "")
                sc = sum(hay.count(t) for t in terms)
                if sc and all(t in hay for t in terms):
                    res.append((sc + 2, {"type": "pit", **self.pit_brief(pid)}))
        if scope in ("all", "map"):
            for code, n in self.nodes.items():
                hay = json.dumps(n, ensure_ascii=False)
                sc = sum(hay.count(t) for t in terms)
                if sc and all(t in hay for t in terms):
                    res.append((sc + 3, {"type": "node", "code": code, "name": n["name"],
                                         "actions": n.get("actions"), "done_criteria": n.get("done_criteria")}))
        res.sort(key=lambda x: -x[0])
        return [r[1] for r in res[:top]]
