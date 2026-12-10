# -*- coding: utf-8 -*-
"""惠策通 · 政策修订影响评估 SwarmSkill 协作内核。

把 workflow.md 定义的五个认知环节落成五个纯函数角色，每个角色一个职责：

- collect     采集者：解析快照、补全缺失 clause_id、按编号对齐
- diff        差异计算者：条款级 added/removed/modified + 数值日期变化
- assess     影响评估者：标签、严重度、待办动作
- review     风险复核者：独立复核高影响条款与待办完整性
- run_swarm   协调者：按序调度四个角色，附加每环节输出与门控结果

设计红线（与 bind.md 一致）：
- 纯标准库，零第三方依赖；
- 所有结论回指 doc_id#clause_id 锚点，不编造条款内容；
- 未变条款零输出；复核者只提意见，不修改他人结果；
- 日期里的数字不算独立数值变化。

平台外运行时（jiuwenSwarm 之外），run_swarm 即为可独立执行的编排器；
平台内运行时，各角色函数可被映射为对应 Agent 的工具实现。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# ---------------------------------------------------------------- 数据结构


@dataclass
class Clause:
    """原文里的一条条款，带定位信息。"""
    doc_id: str
    clause_id: str        # 条款编号，如 "3.2"、"附则-1"
    text: str             # 条款正文
    url: str               # 原始文档 URL
    auto_generated: bool = False  # clause_id 是否由行号补全

    def anchor(self) -> str:
        return f"{self.doc_id}#{self.clause_id}"


@dataclass
class Snapshot:
    """一个版本的政策快照：一组条款 + 元数据。"""
    version: str
    docs: list[Clause] = field(default_factory=list)
    title: str = ""

    def index(self) -> dict[str, Clause]:
        return {c.clause_id: c for c in self.docs}

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Snapshot":
        if not isinstance(raw, dict):
            raise ValueError("快照必须是 JSON 对象")
        if "version" not in raw:
            raise ValueError("快照缺少 version 字段")
        if not isinstance(raw.get("docs", []), list):
            raise ValueError("快照 docs 必须是列表")
        snap = cls(version=str(raw["version"]), title=raw.get("title", ""))
        for doc in raw.get("docs", []):
            doc_id = str(doc["doc_id"])
            url = doc.get("url", "")
            for i, line in enumerate(doc.get("clauses", []), start=1):
                text = str(line["text"]).strip()
                cid = line.get("clause_id")
                auto = cid is None or str(cid).strip() == ""
                clause_id = str(cid).strip() if not auto else f"L{i}"
                snap.docs.append(Clause(
                    doc_id=doc_id, clause_id=clause_id, text=text,
                    url=url, auto_generated=auto,
                ))
        return snap


@dataclass
class AlignedPair:
    """collector 产出：一条条款的新旧对齐结果。"""
    clause_id: str
    old: Clause | None = None
    new: Clause | None = None

    def status(self) -> str:
        if self.old is None:
            return "added"
        if self.new is None:
            return "removed"
        return "modified" if self.old.text != self.new.text else "unchanged"


# ---------------------------------------------------------------- 角色 1：collector

def collect(old_snap: Snapshot, new_snap: Snapshot) -> dict[str, Any]:
    """采集者：对齐两个快照的条款，输出映射表。

    质量门控：同 clause_id 两侧出现即视为同一条款；
    缺失编号在 Snapshot.from_dict 已按行号补全并标注 auto_generated。
    """
    old_idx, new_idx = old_snap.index(), new_snap.index()
    aligned: list[AlignedPair] = []
    for cid in sorted(set(old_idx) | set(new_idx), key=_cid_sort_key):
        pair = AlignedPair(clause_id=cid,
                           old=old_idx.get(cid), new=new_idx.get(cid))
        aligned.append(pair)
    auto_ids = sorted(
        {c.clause_id for c in old_snap.docs + new_snap.docs if c.auto_generated})
    return {
        "role": "collector",
        "old_version": old_snap.version,
        "new_version": new_snap.version,
        "old_title": old_snap.title,
        "new_title": new_snap.title,
        "aligned_count": len(aligned),
        "auto_generated_ids": auto_ids,
        "aligned": [
            {
                "clause_id": p.clause_id,
                "status": p.status(),
                "old": _clause_brief(p.old),
                "new": _clause_brief(p.new),
            }
            for p in aligned
        ],
    }


def _cid_sort_key(cid: str):
    """条款编号排序键：纯数字编号按数值排，其余按字符串排。"""
    return (0, float(cid), "") if re.fullmatch(r"\d+(\.\d+)*", cid) \
        else (1, 0.0, cid)


def _clause_brief(c: Clause | None) -> dict[str, Any] | None:
    if c is None:
        return None
    return {"doc_id": c.doc_id, "clause_id": c.clause_id,
            "text": c.text, "url": c.url}


# ---------------------------------------------------------------- 角色 2：differ

RE_NUM = re.compile(r"(?<![\d-])(\d+(?:\.\d+)?)\s*(万|亿|元|人|%|％|个月|年|日|次|倍)?")
RE_DATE = re.compile(r"(\d{4})[-年/](\d{1,2})[-月/](\d{1,2})日?")


def extract_numbers(text: str) -> list[dict[str, Any]]:
    """抽取 (数值, 单位, 原文片段)，去重保序；完整日期里的数字不计入。"""
    date_spans = [(m.start(), m.end()) for m in RE_DATE.finditer(text)]

    def in_date(pos: int) -> bool:
        return any(s <= pos < e for s, e in date_spans)

    seen: set[tuple[str, str]] = set()
    out: list[dict[str, Any]] = []
    for m in RE_NUM.finditer(text):
        if in_date(m.start()):
            continue
        num, unit = m.group(1), (m.group(2) or "").replace("％", "%")
        key = (num, unit)
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "num": float(num) if "." in num else int(num),
            "unit": unit,
            "raw": m.group(0).strip(),
            "pos": m.start(),
        })
    return out


def extract_dates(text: str) -> list[dict[str, Any]]:
    """抽取日期，返回 ISO 格式 + 原文片段。"""
    out = []
    for m in RE_DATE.finditer(text):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        out.append({"iso": f"{y:04d}-{mo:02d}-{d:02d}", "raw": m.group(0)})
    return out


def normalize_number(n: float, unit: str) -> tuple[float, str]:
    """金额归一到可比单位（万 / 人 / %），无法归一的原样返回。"""
    if unit == "亿":
        return n * 10000.0, "万"
    if unit == "元":
        return n / 10000.0, "万"
    if unit == "％":
        return n, "%"
    return n, unit


def _diff_texts(old_text: str, new_text: str) -> list[dict[str, Any]]:
    """比对两条条款文本：数值变化、日期变化（顺序稳定）。"""
    changes: list[dict[str, Any]] = []

    old_nums = {(n["num"], n["unit"]): n for n in extract_numbers(old_text)}
    new_nums = {(n["num"], n["unit"]): n for n in extract_numbers(new_text)}
    for key in sorted(set(old_nums) | set(new_nums),
                     key=lambda k: (old_nums.get(k, new_nums.get(k))["pos"],
                                    str(k[0]))):
        if key in old_nums and key in new_nums:
            continue
        o, n = old_nums.get(key), new_nums.get(key)
        if o and not n:
            changes.append({"type": "number", "change": "removed",
                            "value": o["raw"], "anchor": o["pos"]})
        elif n and not o:
            changes.append({"type": "number", "change": "added",
                            "value": n["raw"], "anchor": n["pos"]})

    # 数值换了单位写法（如 300万 -> 3000000元）时按归一化值比对措辞变化
    old_norm: dict[tuple[float, str], dict[str, Any]] = {}
    for n in extract_numbers(old_text):
        val, unit = normalize_number(n["num"], n["unit"])
        if unit in ("万", "人", "%"):
            old_norm[(val, unit)] = n
    new_norm: dict[tuple[float, str], dict[str, Any]] = {}
    for n in extract_numbers(new_text):
        val, unit = normalize_number(n["num"], n["unit"])
        if unit in ("万", "人", "%"):
            new_norm[(val, unit)] = n
    for key in set(old_norm) & set(new_norm):
        if old_norm[key]["raw"] != new_norm[key]["raw"]:
            changes.append({"type": "number", "change": "reworded",
                            "value": f"{old_norm[key]['raw']} -> {new_norm[key]['raw']}",
                            "anchor": new_norm[key]["pos"]})

    old_dates = {d["iso"]: d for d in extract_dates(old_text)}
    new_dates = {d["iso"]: d for d in extract_dates(new_text)}
    for iso in sorted(set(old_dates) | set(new_dates)):
        if iso not in old_dates:
            changes.append({"type": "date", "change": "added",
                            "value": new_dates[iso]["raw"]})
        elif iso not in new_dates:
            changes.append({"type": "date", "change": "removed",
                            "value": old_dates[iso]["raw"]})
    return changes


def diff(old_snap: Snapshot, new_snap: Snapshot,
         collection: dict[str, Any] | None = None) -> dict[str, Any]:
    """差异计算者：基于 collector 的对齐结果输出差异清单。

    质量门控：未变条款不输出；changes 顺序按原文位置稳定。
    """
    if collection is None:
        collection = collect(old_snap, new_snap)
    diffs: list[dict[str, Any]] = []
    for item in collection["aligned"]:
        p = AlignedPair(clause_id=item["clause_id"],
                       old=_clause_to_dataclass(item["old"]),
                       new=_clause_to_dataclass(item["new"]))
        if p.status() == "unchanged":
            continue  # 未变条款零输出
        entry: dict[str, Any] = {
            "kind": p.status(),
            "clause_id": p.clause_id,
            "anchor": (p.new or p.old).anchor(),  # type: ignore[call-overload]
            "url": (p.new or p.old).url,          # type: ignore[union-attr]
            "text_old": p.old.text if p.old else None,
            "text_new": p.new.text if p.new else None,
            "changes": [],
        }
        if p.status() == "modified" and p.old and p.new:
            entry["changes"] = _diff_texts(p.old.text, p.new.text)
        diffs.append(entry)
    order = {"modified": 0, "added": 1, "removed": 2}

    def _sort_key(d):
        kind_rank = order[d["kind"]]
        return (kind_rank, d["clause_id"])

    diffs.sort(key=_sort_key)
    return {
        "role": "differ",
        "diff_count": len(diffs),
        "by_kind": {
            "modified": sum(1 for d in diffs if d["kind"] == "modified"),
            "added": sum(1 for d in diffs if d["kind"] == "added"),
            "removed": sum(1 for d in diffs if d["kind"] == "removed"),
        },
        "diffs": diffs,
    }


def _clause_to_dataclass(brief: dict[str, Any] | None) -> Clause | None:
    if brief is None:
        return None
    return Clause(doc_id=brief["doc_id"], clause_id=brief["clause_id"],
                  text=brief["text"], url=brief.get("url", ""))


# ---------------------------------------------------------------- 角色 3：impact-analyst

IMPACT_KEYWORDS = {
    "门槛": ["门槛", "不超过", "不低于", "以下", "以上", "以内"],
    "比例": ["比例", "加计", "减按", "分摊", "扣除率", "征收率"],
    "期限": ["有效期", "施行", "执行期限", "截至", "起施行"],
    "申报": ["申报", "备案", "材料", "留存备查", "汇算清缴"],
    "资格": ["小型微利", "一般纳税人", "小规模", "高新", "科技型"],
}


def classify_impact(entry: dict[str, Any]) -> dict[str, Any]:
    """给一条差异打影响标签与严重度（规则与 bind.md 一致）。"""
    text = entry.get("text_new") or entry.get("text_old") or ""
    tags = []
    for tag, kws in IMPACT_KEYWORDS.items():
        if any(re.search(kw, text) for kw in kws):
            tags.append(tag)
    severity = _severity(entry, tags)
    return {"tags": tags, "severity": severity}


def _severity(entry: dict[str, Any], tags: list[str]) -> str:
    """high = 数值/日期变化且命中门槛/比例/期限；added/removed 一律 medium。"""
    if entry["kind"] in ("added", "removed"):
        return "medium"
    has_hard = any(t in tags for t in ("门槛", "比例", "期限"))
    if has_hard and entry["changes"]:
        return "high"
    if entry["changes"]:
        return "medium"
    return "low"


def assess(diff_result: dict[str, Any]) -> dict[str, Any]:
    """影响评估者：标签、严重度、待办动作。

    质量门控：待办只来源于 high 条款；每个字段回指锚点。
    """
    counts = {"high": 0, "medium": 0, "low": 0}
    tag_counts: dict[str, int] = {}
    clauses = []
    for entry in diff_result["diffs"]:
        info = classify_impact(entry)
        counts[info["severity"]] += 1
        for t in info["tags"]:
            tag_counts[t] = tag_counts.get(t, 0) + 1
        clauses.append({**entry, "severity": info["severity"],
                        "tags": info["tags"]})
    actions = _derive_actions(clauses)
    return {
        "role": "impact-analyst",
        "summary": {
            "total": len(clauses),
            "by_severity": counts,
            "by_kind": diff_result["by_kind"],
            "by_tag": tag_counts,
        },
        "clauses": clauses,
        "actions": actions,
    }


def _derive_actions(clauses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """从高影响条款推导待办动作，动作与标签一一对应。"""
    items = []
    for c in clauses:
        if c["severity"] != "high":
            continue
        action = "复核该条款对应的申报口径与留存材料"
        if "申报" in c["tags"]:
            action = "按新条款更新申报材料清单与留存备查资料"
        elif "门槛" in c["tags"]:
            action = "重新核对适用门槛，确认企业仍在/新增适用范围内"
        elif "期限" in c["tags"]:
            action = "核对政策有效期，调整申报窗口计划"
        items.append({"clause_id": c["clause_id"], "anchor": c["anchor"],
                      "action": action, "severity": c["severity"]})
    return items


# ---------------------------------------------------------------- 角色 4：risk-reviewer

def review(assess_result: dict[str, Any]) -> dict[str, Any]:
    """风险复核者：独立复核，只提意见，不修改他人结果。

    规则：
    - 每个 high 条款给出 confirmed / questioned 意见及理由；
    - 复核待办完整性：high 条款必须都有对应 action，否则列入 missing；
    - added/removed 条款核对是否应有而未有待办（medium 不强制）。
    """
    reviews = []
    high_ids = {c["clause_id"] for c in assess_result["clauses"]
                if c["severity"] == "high"}
    action_ids = {a["clause_id"] for a in assess_result["actions"]}
    for c in assess_result["clauses"]:
        if c["severity"] != "high":
            continue
        has_change = bool(c["changes"])
        verdict = "confirmed"
        reason = ""
        if not has_change:
            verdict = "questioned"
            reason = "高严重度但无具体数值/日期变化，建议人工复核"
        elif not c["tags"]:
            verdict = "questioned"
            reason = "高严重度但无影响标签，分类可能不完整"
        else:
            reason = f"数值/日期变化明确且命中{'/'.join(c['tags'])}标签，确认高影响"
        reviews.append({"clause_id": c["clause_id"], "verdict": verdict,
                        "reason": reason})
    missing = sorted(high_ids - action_ids)
    return {
        "role": "risk-reviewer",
        "reviewed_high": len(reviews),
        "reviews": reviews,
        "missing_actions": [
            {"clause_id": cid,
             "note": "该条款被评为 high 但缺少待办动作，需人工确认"}
            for cid in missing],
    }


# ---------------------------------------------------------------- 协调者：run_swarm


def run_swarm(old_raw: dict[str, Any], new_raw: dict[str, Any],
               do_review: bool = True) -> dict[str, Any]:
    """协调者：按 workflow.md 顺序调度四个角色，输出完整报告。

    每个环节的输出都保留在 steps 里，平台内可被逐环节映射为
    对应 Agent 的产出；平台外运行时本报告即最终交付。
    """
    steps: dict[str, Any] = {}
    old_snap = Snapshot.from_dict(old_raw)
    new_snap = Snapshot.from_dict(new_raw)

    steps["collector"] = collection = collect(old_snap, new_snap)
    steps["differ"] = diff_result = diff(old_snap, new_snap, collection)
    steps["impact-analyst"] = assess_result = assess(diff_result)
    if do_review:
        steps["risk-reviewer"] = review_result = review(assess_result)
    else:
        review_result = {"role": "risk-reviewer", "skipped": True,
                        "reason": "bind.md 降级规则：复核环节被跳过"}

    summary = assess_result["summary"]
    return {
        "skill": "huicetong-policy-revision-swarm",
        "meta": {
            "old_version": old_snap.version,
            "new_version": new_snap.version,
            "old_title": old_snap.title,
            "new_title": new_snap.title,
            "auto_generated_ids": collection["auto_generated_ids"],
        },
        "summary": summary,
        "clauses": assess_result["clauses"],
        "actions": assess_result["actions"],
        "review": review_result,
        "steps": steps,
    }


def render_markdown(report: dict[str, Any]) -> str:
    """协调者：把 JSON 报告渲染为人读 Markdown 摘要。"""
    s = report["summary"]
    sev, kind = s["by_severity"], s["by_kind"]
    meta = report["meta"]
    lines = [
        "# 政策修订影响评估报告",
        "",
        f"- 版本：{meta['old_version']} -> {meta['new_version']}",
        f"- 旧版：{meta['old_title']}",
        f"- 新版：{meta['new_title']}",
        "",
        "## 差异统计",
        "",
        f"- 差异条款：{s['total']}（修改 {kind['modified']} / "
        f"新增 {kind['added']} / 删除 {kind['removed']}）",
        f"- 严重度：high {sev['high']} / medium {sev['medium']} / low {sev['low']}",
        "",
        "## 高影响条款",
        "",
    ]
    high = [c for c in report["clauses"] if c["severity"] == "high"]
    if not high:
        lines.append("（无）")
    for c in high:
        lines.append(f"### {c['anchor']}（{c['kind']}，标签：{'/'.join(c['tags'])}）")
        if c["text_old"]:
            lines.append(f"- 旧：{c['text_old']}")
        if c["text_new"]:
            lines.append(f"- 新：{c['text_new']}")
        for chg in c["changes"]:
            lines.append(
                f"- 变化：[{chg.get('type', '')}] "
                f"{chg.get('change', '')} {chg.get('value', '')}".rstrip())
        lines.append("")
    lines += ["## 待办动作", ""]
    if not report["actions"]:
        lines.append("（无高影响待办）")
    for a in report["actions"]:
        lines.append(f"- [{a['anchor']}] {a['action']}")
    lines += ["", "## 复核意见", ""]
    rv = report.get("review", {})
    if rv.get("skipped"):
        lines.append("（复核环节已跳过）")
    else:
        for r in rv.get("reviews", []):
            lines.append(f"- [{r['clause_id']}] {r['verdict']}：{r['reason']}")
        for m in rv.get("missing_actions", []):
            lines.append(f"- [{m['clause_id']}] 缺失待办：{m['note']}")
    return "\n".join(lines) + "\n"