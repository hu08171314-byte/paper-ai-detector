# -*- coding: utf-8 -*-
"""报告生成：控制台输出、Markdown 报告、HTML 报告。"""

import html
from datetime import datetime

from analyzer import build_highlight_html, summary_lines
from rules import CATEGORY_ORDER, LEVEL_LABEL


def print_console(text, findings, stats, show_text=True, color=True):
    """在终端打印检测结果。"""
    if not color:
        import re
        global _ANSI_RE
        _ANSI_RE = re.compile(r"\033\[[0-9;]*m")

    def clean(s):
        return _ANSI_RE.sub("", s) if not color else s

    print("=" * 64)
    print("论文 AI 味检测报告")
    print("=" * 64)
    for line in summary_lines(stats):
        print(clean(line))
    print("-" * 64)

    if show_text:
        from analyzer import highlighted_text
        print("【高亮文本】高=红  中=黄  低=青")
        print(clean(highlighted_text(text, findings)))
        print("-" * 64)

    if findings:
        print("【问题清单】")
        for i, f in enumerate(findings, 1):
            print(
                "{0:>3}. [第{1}行][{2}级][{3}] {4}".format(
                    i, f.line, LEVEL_LABEL[f.level], f.category, f.rule_id
                )
            )
            print("     命中：{0}".format(clean(f.text.replace("\n", " "))))
            print("     原因：{0}".format(f.why))
            print("     建议：{0}".format(f.suggestion))
    else:
        print("未检测到规则库中的问题表达。")


_ANSI_RE = None


def markdown_report(text, findings, stats, source="输入文本"):
    """生成 Markdown 报告字符串。"""
    lines = [
        "# 论文 AI 味检测报告",
        "",
        "- 检测时间：{0}".format(datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        "- 来源：{0}".format(source),
        "- 评分：**{0}/100 — {1}**".format(stats["score"], stats["grade"]),
        "- 字符数：{0}".format(stats["chars"]),
        "- 问题总数：{0}（每千字 {1}）".format(stats["total"], stats["per_1000_chars"]),
        "",
        "## 统计概览",
        "",
        "| 分类 | 数量 |",
        "| --- | ---: |",
    ]
    for cat in CATEGORY_ORDER:
        lines.append("| {0} | {1} |".format(cat, stats["by_category"][cat]))
    lines += [
        "",
        "| 等级 | 数量 |",
        "| --- | ---: |",
        "| 高 | {0} |".format(stats["by_level"]["high"]),
        "| 中 | {0} |".format(stats["by_level"]["medium"]),
        "| 低 | {0} |".format(stats["by_level"]["low"]),
        "",
        "## 问题清单",
        "",
    ]
    if not findings:
        lines.append("未检测到规则库中的问题表达。")
    else:
        lines += [
            "| # | 行 | 等级 | 分类 | 命中文本 | 建议 |",
            "| ---: | ---: | :---: | --- | --- | --- |",
        ]
        for i, f in enumerate(findings, 1):
            hit = f.text.replace("\n", " ").replace("|", "\\|")
            sug = f.suggestion.replace("|", "\\|")
            lines.append(
                "| {0} | {1} | {2} | {3} | {4} | {5} |".format(
                    i, f.line, LEVEL_LABEL[f.level], f.category, hit, sug
                )
            )
        lines += ["", "## 原文（问题已标注）", "", "```"]
        cursor = 0
        for f in findings:
            if f.start < cursor:
                continue
            lines.append(text[cursor:f.start])
            lines.append("【{0}】{1}【/{0}】".format(LEVEL_LABEL[f.level], f.text))
            cursor = f.end
        lines.append(text[cursor:])
        lines.append("```")
    lines.append("")
    return "\n".join(lines)


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>论文 AI 味检测报告</title>
<style>
body{{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;max-width:900px;margin:40px auto;padding:0 20px;color:#222;line-height:1.7}}
h1{{border-bottom:2px solid #444;padding-bottom:8px}}
meta{{color:#555}}
table{{border-collapse:collapse;width:100%;margin:16px 0}}
th,td{{border:1px solid #ccc;padding:6px 10px;text-align:left}}
th{{background:#f2f2f2}}
mark{{padding:1px 2px;border-radius:3px}}
.lv-high{{background:#ffd6d6}}
.lv-medium{{background:#fff3c4}}
.lv-low{{background:#d9f3f7}}
pre{{background:#f7f7f7;padding:14px;border-radius:6px;white-space:pre-wrap;word-break:break-all}}
</style></head><body>
<h1>论文 AI 味检测报告</h1>
<p class="meta">检测时间：{time}　|　来源：{source}　|　评分：<b>{score}/100 — {grade}</b></p>
<p class="meta">字符数：{chars}　|　问题总数：{total}（每千字 {density}）</p>
<h2>统计概览</h2>
<table><tr><th>分类</th><th>数量</th></tr>{cat_rows}</table>
<h2>问题清单</h2>
<table><tr><th>#</th><th>行</th><th>等级</th><th>分类</th><th>命中文本</th><th>建议</th></tr>{finding_rows}</table>
<h2>原文（问题已标注）</h2>
<pre>{body}</pre>
</body></html>"""


def html_report(text, findings, stats, source="输入文本"):
    cat_rows = "".join(
        "<tr><td>{0}</td><td>{1}</td></tr>".format(cat, stats["by_category"][cat])
        for cat in CATEGORY_ORDER
    )
    finding_rows = ""
    for i, f in enumerate(findings, 1):
        finding_rows += (
            "<tr><td>{0}</td><td>{1}</td><td>{2}</td><td>{3}</td><td>{4}</td><td>{5}</td></tr>"
        ).format(
            i,
            f.line,
            LEVEL_LABEL[f.level],
            html.escape(f.category),
            html.escape(f.text.replace("\n", " ")),
            html.escape(f.suggestion),
        )
    if not finding_rows:
        finding_rows = '<tr><td colspan="6">未检测到规则库中的问题表达。</td></tr>'
    return HTML_TEMPLATE.format(
        time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        source=html.escape(source),
        score=stats["score"],
        grade=html.escape(stats["grade"]),
        chars=stats["chars"],
        total=stats["total"],
        density=stats["per_1000_chars"],
        cat_rows=cat_rows,
        finding_rows=finding_rows,
        body=build_highlight_html(text, findings),
    )
