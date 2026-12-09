# -*- coding: utf-8 -*-
"""检测引擎：根据规则库扫描文本，定位问题并计算 AI 味评分。"""

import re
from dataclasses import dataclass, asdict

from rules import RULES, CATEGORY_ORDER, LEVEL_LABEL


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

    def as_dict(self):
        return asdict(self)


# 各等级扣分（放宽：命中问题扣分减半，文本更不易被判 AI 味重）
LEVEL_PENALTY = {"high": 3, "medium": 1.5, "low": 0.5}


def line_of(text, pos):
    """返回 pos 所在的行号（从 1 开始）。"""
    return text.count("\n", 0, pos) + 1


def analyze(text):
    """扫描文本，返回 (findings, stats)。"""
    findings = []
    for rule in RULES:
        try:
            pattern = re.compile(rule["pattern"], re.DOTALL)
        except re.error:
            continue
        for m in pattern.finditer(text):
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
                )
            )

    # 按位置排序，便于高亮输出
    findings.sort(key=lambda f: (f.start, f.end))

    stats = {
        "total": len(findings),
        "by_category": {c: 0 for c in CATEGORY_ORDER},
        "by_level": {"high": 0, "medium": 0, "low": 0},
        "chars": len(text.strip()),
        "per_1000_chars": 0.0,
        "score": 100,
        "grade": "",
    }
    for f in findings:
        stats["by_category"][f.category] = stats["by_category"].get(f.category, 0) + 1
        stats["by_level"][f.level] += 1

    if stats["chars"] > 0:
        stats["per_1000_chars"] = round(stats["total"] / stats["chars"] * 1000, 2)

    penalty = sum(LEVEL_PENALTY[f.level] for f in findings)
    # 密度修正：仅对较长文本（>=300 字）生效，避免短文本被过度扣分；
    # 放宽：每千字问题数超过 12 才触发密度扣分，系数 0.3，最多额外扣 10 分
    density_extra = 0.0
    if stats["chars"] >= 300 and stats["per_1000_chars"] > 12:
        density_extra = min(10.0, (stats["per_1000_chars"] - 12) * 0.3)
    stats["score"] = max(0, round(100 - penalty - density_extra, 1))

    s = stats["score"]
    # 等级门槛下移（放宽）：同样的命中量，评分更易落在更自然的档位
    if s >= 85:
        stats["grade"] = "自然，AI 味很低"
    elif s >= 65:
        stats["grade"] = "较自然，少量痕迹"
    elif s >= 50:
        stats["grade"] = "AI 味较明显"
    elif s >= 30:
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
    return lines
