# -*- coding: utf-8 -*-
"""检测引擎：根据规则库扫描文本，定位问题并计算 AI 味评分。"""

import math
import re
from dataclasses import dataclass, asdict

from rules import RULES, CATEGORY_ORDER, LEVEL_LABEL
from structure import analyze_structure


@dataclass
class Finding:
    rule_id: str
    category: str
    level: str
    text: str
    start: int
    end: int
    line: int
    suggestion: str
    why: str
    weight: float = 0.0

    def as_dict(self):
        return asdict(self)


# 各等级权重（沿用 3 / 1.5 / 0.5），但只在本处计一次：重叠区间不再重复扣分
LEVEL_WEIGHT = {"high": 3.0, "medium": 1.5, "low": 0.5}
LEVEL_PENALTY = LEVEL_WEIGHT  # 旧名字，外部若有引用保持可用

# 评分口径：按「每百字加权分」判定，而不是按命中条数累加。
# 这样 3000 字的论文和 300 字的摘要用同一把尺子，长文不会因为字多而被稀释。
DENSITY_DECAY = 2.5      # 分数 = 100 * exp(-每百字加权密度 / 2.5)，指数衰减避免直接扣成 0
MIN_UNIT_CHARS = 300     # 短文本按 300 字计：一份摘要不该因为短而被判重罪

# 密度触发型规则：单独一两处不算问题（如学术写作里正常的"可能"）
DENSITY_RULES = {"D01"}
DENSITY_RULE_LIMIT = {"D01": 3.0}   # 每百字允许出现 3 处，超出才计分

# 不参与检测的区域：参考文献段、图表题注行、方括号文献条目、转引原文
RE_REF_HEADING = re.compile(r"^[ \t]*(参考文献|References)[ \t]*[:：]?[ \t]*$", re.M | re.I)
RE_CAPTION = re.compile(r"^[ \t]*(图|表|Figure|Table)[ \t]*\d+[^\n]*$", re.M | re.I)
RE_BIB_ITEM = re.compile(r"^[ \t]*\[\d+\][^\n]*$", re.M)
RE_QUOTED = re.compile(r"[“\"][^”\"]{6,}[”\"]")
QUOTE_CUES = ("写道", "指出", "认为", "提出", "称", "原文", "载于", "所述")


def _masked_ranges(text):
    """返回不应计入问题的区间 [(start, end), ...]，已合并重叠。"""
    ranges = []

    m = None
    for m in RE_REF_HEADING.finditer(text):
        pass
    if m is not None:
        ranges.append((m.start(), len(text)))

    for pattern in (RE_CAPTION, RE_BIB_ITEM):
        for hit in pattern.finditer(text):
            ranges.append((hit.start(), hit.end()))

    for hit in RE_QUOTED.finditer(text):
        before = text[max(0, hit.start() - 40):hit.start()]
        if any(cue in before for cue in QUOTE_CUES):
            ranges.append((hit.start(), hit.end()))

    ranges.sort()
    merged = []
    for start, end in ranges:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _is_masked(pos, ranges):
    for start, end in ranges:
        if start <= pos < end:
            return True
        if pos < start:
            break
    return False


def _drop_overlaps(findings):
    """同一处文字只算一个问题。

    规则天然会重叠：'为社会发展做出了巨大贡献' 同时命中 B01 和 T02，
    原来的实现两处都扣分，等于一句话罚两次。这里按「起点靠前、等级高、
    更长」优先保留，其余丢弃。
    """
    ordered = sorted(findings, key=lambda f: (f.start, -LEVEL_WEIGHT[f.level], -(f.end - f.start)))
    kept = []
    last_end = -1
    for f in ordered:
        if f.start >= last_end:
            kept.append(f)
            last_end = f.end
    return kept


def line_of(text, pos):
    """返回 pos 所在的行号（从 1 开始）。"""
    return text.count("\n", 0, pos) + 1


def analyze(text):
    """扫描文本，返回 (findings, stats)。"""
    masked = _masked_ranges(text)
    findings = []
    for rule in RULES:
        try:
            pattern = re.compile(rule["pattern"], re.DOTALL)
        except re.error:
            continue
        for m in pattern.finditer(text):
            if _is_masked(m.start(), masked):
                continue
            findings.append(
                Finding(
                    rule_id=rule["id"],
                    category=rule["category"],
                    level=rule["level"],
                    text=m.group(0),
                    start=m.start(),
                    end=m.end(),
                    line=line_of(text, m.start()),
                    suggestion=rule["suggest"],
                    why=rule["why"],
                    weight=LEVEL_WEIGHT[rule["level"]],
                )
            )

    # 按位置排序，便于高亮输出
    findings.sort(key=lambda f: (f.start, f.end))
    findings = _drop_overlaps(findings)

    stats = {
        "total": len(findings),
        "by_category": {c: 0 for c in CATEGORY_ORDER},
        "by_level": {"high": 0, "medium": 0, "low": 0},
        "chars": len(text.strip()),
        "per_1000_chars": 0.0,
        "per_100_chars": 0.0,
        "score": 100,
        "grade": "",
    }

    # 密度触发型规则：先统计全文出现次数，未超限的整条不计分也不列出
    chars = max(stats["chars"], 1)
    for rule_id in DENSITY_RULES:
        hits = [f for f in findings if f.rule_id == rule_id]
        limit = DENSITY_RULE_LIMIT.get(rule_id, 3.0)
        if hits and len(hits) / (chars / 100.0) <= limit:
            findings = [f for f in findings if f.rule_id != rule_id]

    for f in findings:
        stats["by_category"][f.category] = stats["by_category"].get(f.category, 0) + 1
        stats["by_level"][f.level] += 1

    stats["total"] = len(findings)
    if stats["chars"] > 0:
        stats["per_1000_chars"] = round(stats["total"] / stats["chars"] * 1000, 2)

    # 每百字加权密度：长度归一化后统一扣分，短文本按 MIN_UNIT_CHARS 兜底
    weighted = sum(f.weight for f in findings)
    unit = max(stats["chars"], MIN_UNIT_CHARS) / 100.0
    stats["per_100_chars"] = round(weighted / unit, 2)
    stats["weighted"] = round(weighted, 2)
    d = stats["per_100_chars"]
    stats["score"] = round(100 * math.exp(-d / DENSITY_DECAY), 1)

    # 结构指标：词表看不出的“整篇节奏太齐”，多条红旗同时出现才扣分（最多 12 分）
    stats["structure"] = analyze_structure(text)
    penalty = stats["structure"].get("penalty") or 0.0
    if penalty:
        stats["score"] = round(max(stats["score"] - penalty, 1.0), 1)

    s = stats["score"]
    if s >= 80:
        stats["grade"] = "自然，AI 味很低"
    elif s >= 60:
        stats["grade"] = "较自然，少量痕迹"
    elif s >= 40:
        stats["grade"] = "AI 味较明显"
    elif s >= 20:
        stats["grade"] = "AI 味明显，建议修改"
    else:
        stats["grade"] = "AI 味严重，需重点润色"

    return findings, stats


def highlighted_text(text, findings):
    """生成带 ANSI 颜色的文本，问题片段按等级染色。"""
    colors = {"high": "\033[91m", "medium": "\033[93m", "low": "\033[96m"}
    reset = "\033[0m"
    out = []
    cursor = 0
    for f in findings:
        if f.start < cursor:
            continue
        out.append(text[cursor:f.start])
        out.append(colors[f.level] + f.text + reset)
        cursor = f.end
    out.append(text[cursor:])
    return "".join(out)


def build_highlight_html(text, findings):
    """生成带 <mark> 的 HTML 片段，用于导出 HTML 报告。"""
    import html

    out = []
    cursor = 0
    for f in findings:
        if f.start < cursor:
            continue
        out.append(html.escape(text[cursor:f.start]))
        out.append(
            '<mark class="lv-{0}" title="{1} · {2}">{3}</mark>'.format(
                f.level,
                html.escape(f.category),
                html.escape(f.suggestion),
                html.escape(f.text),
            )
        )
        cursor = f.end
    out.append(html.escape(text[cursor:]))
    return "".join(out).replace("\n", "<br>")


def recheck(text):
    """对改稿后的文本再跑一次检测，返回 (findings, stats)。

    用于自动改稿后的复检：标明「改完仍残留 N 处需人工处理」，
    避免误以为改稿已经把 AI 味表达清干净。
    """
    return analyze(text)


def summary_lines(stats):
    """返回统计摘要的字符串列表。"""
    lines = [
        "字符数：{0}".format(stats["chars"]),
        "问题总数：{0}（每千字 {1}）".format(stats["total"], stats["per_1000_chars"]),
        "评分：{0}/100 — {1}".format(stats["score"], stats["grade"]),
        "等级分布：高 {0} / 中 {1} / 低 {2}".format(
            stats["by_level"]["high"],
            stats["by_level"]["medium"],
            stats["by_level"]["low"],
        ),
        "分类统计：",
    ]
    for cat in CATEGORY_ORDER:
        lines.append("  - {0}: {1}".format(cat, stats["by_category"][cat]))

    structure = stats.get("structure") or {}
    if structure.get("available"):
        m = structure["metrics"]
        parts = []
        if m.get("sentence_cv") is not None:
            parts.append("句长变异 {0}".format(m["sentence_cv"]))
        if m.get("paragraph_cv") is not None:
            parts.append("段落变异 {0}".format(m["paragraph_cv"]))
        if m.get("connector_ratio") is not None:
            parts.append("连接词开头 {0}%".format(int(m["connector_ratio"] * 100)))
        if m.get("ngram_repeat") is not None:
            parts.append("4字重复 {0}%".format(round(m["ngram_repeat"] * 100, 1)))
        lines.append("结构指标：" + "，".join(parts) if parts else "结构指标：样本不足")
        for note in structure["flags"]:
            lines.append("  - {0}".format(note))
        if structure["penalty"]:
            lines.append("  - 结构异常共 {0} 项，已从评分中扣 {1} 分".format(
                len(structure["flags"]), structure["penalty"]))
    return lines
