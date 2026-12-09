# -*- coding: utf-8 -*-
"""报告生成：控制台输出、Markdown 报告、HTML 报告。"""

import html
from datetime import datetime

from analyzer import build_highlight_html, summary_lines
from rules import CATEGORY_ORDER, LEVEL_LABEL
from plagiarism import summary_lines as plag_summary_lines


def print_console(text, findings, stats, show_text=True, color=True, plag=None):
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
    if plag is not None:
        print("-" * 64)
        for line in plag_summary_lines(plag):
            print(clean(line))
        if plag.segments:
            print("  重复片段（前 10 处）：")
            for seg in plag.segments[:10]:
                extra = ""
                if seg.source == "自我重复":
                    extra = "（与第 {0} 行重复 {1} 次）".format(seg.ref_line, seg.count)
                elif seg.source == "常见表述":
                    extra = "（命中 {0} 处通用句式）".format(seg.count)
                print(
                    "    - 第{0}行 [{1}]{2} {3}".format(
                        seg.line, seg.source, extra, seg.text.replace("\n", " ")[:40]
                    )
                )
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


def markdown_report(text, findings, stats, source="输入文本", plag=None, ai_result=None):
    """生成 Markdown 报告字符串。"""
    lines = [
        "# 论文 AI 味检测报告",
        "",
        "- 检测时间：{0}".format(datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        "- 来源：{0}".format(source),
        "- 评分：**{0}/100 — {1}**".format(stats["score"], stats["grade"]),
        "- 字符数：{0}".format(stats["chars"]),
        "- 问题总数：{0}（每千字 {1}）".format(stats["total"], stats["per_1000_chars"]),
    ]
    if plag is not None:
        lines += [
            "- 文内重复度（自我重复 + 常见学术表述重合）：**{0}% — {1}**".format(
                plag.rate, plag.level),
            "- 自我重复率：**{0}%**（{1} 字，可精简的冗余篇幅）".format(
                plag.self_rate, plag.self_chars),
            "- 常见表述重合率：**{0}%**（{1} 字，通用套话占比）".format(
                plag.common_rate, plag.common_chars),
            "- 统计字数：{0}    重复字数合计：{1}".format(
                plag.total_chars, plag.dup_chars),
        ]
    if plag is not None:
        lines += ["", "> 口径说明：{0}".format(plag.note)]
    lines += [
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
    # 联网 AI 深度检测
    if ai_result is not None:
        try:
            from ai_api import markdown_section
            lines.append(markdown_section(ai_result))
        except Exception:
            pass
    # 重复片段
    if plag is not None and plag.segments:
        lines += ["", "## 重复片段（文内重复检测）", ""]
        lines += [
            "| # | 行 | 来源 | 重复/重合字数 | 重复文字 | 参考 |",
            "| ---: | ---: | --- | ---: | --- | --- |",
        ]
        for i, seg in enumerate(plag.segments, 1):
            hit = seg.text.replace("\n", " ").replace("|", "\\|")
            ref = seg.matched.replace("\n", " ").replace("|", "\\|")
            lines.append(
                "| {0} | {1} | {2} | {3} | {4} | {5} |".format(
                    i, seg.line, seg.source, seg.count, hit[:60], ref[:60]
                )
            )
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
<p class="meta">文内重复度：<b>{plag_rate}% — {plag_level}</b>　|　自我重复率 <b>{plag_self}%</b>（{plag_self_chars} 字）　|　常见表述重合率 <b>{plag_common}%</b>（{plag_common_chars} 字）</p>
<p class="meta">{plag_note}</p>
<h2>统计概览</h2>
<table><tr><th>分类</th><th>数量</th></tr>{cat_rows}</table>
<h2>问题清单</h2>
<table><tr><th>#</th><th>行</th><th>等级</th><th>分类</th><th>命中文本</th><th>建议</th></tr>{finding_rows}</table>
{ai_section}
{plag_section}
<h2>原文（问题已标注）</h2>
<pre>{body}</pre>
</body></html>"""


def html_report(text, findings, stats, source="输入文本", plag=None, ai_result=None):
    ai_section = ""
    if ai_result is not None:
        try:
            from ai_api import AIDeepResult
            if ai_result.ok:
                ai_rows = "".join(
                    "<tr><td>{0}</td><td>{1}</td><td>{2}</td><td>{3}</td><td>{4}</td><td>{5}</td></tr>".format(
                        i,
                        iss.line or "-",
                        html.escape(iss.severity),
                        html.escape(iss.quote.replace("\n", " ")),
                        html.escape(iss.reason),
                        html.escape(iss.suggestion),
                    )
                    for i, iss in enumerate(ai_result.issues, 1)
                )
                if not ai_rows:
                    ai_rows = '<tr><td colspan="6">未发现明显 AI 写作痕迹。</td></tr>'
                tips = "".join("<li>{0}</li>".format(html.escape(t)) for t in ai_result.rewrite_tips)
                tip_html = "<h3>整体改写建议</h3><ul>{0}</ul>".format(tips) if tips else ""
                ai_section = (
                    "<h2>联网 AI 深度检测（大模型语义判断）</h2>"
                    "<p class=\"meta\">AI 味强度：<b>{0}/100 — {1}</b>　|　模型：{2}</p>"
                    "<p>{3}</p>"
                    "<table><tr><th>#</th><th>行</th><th>等级</th><th>原文片段</th><th>原因</th><th>修改建议</th></tr>{4}</table>"
                    "{5}".format(
                        ai_result.score, html.escape(ai_result.verdict),
                        html.escape(ai_result.model or "-"), html.escape(ai_result.summary),
                        ai_rows, tip_html,
                    )
                )
            else:
                ai_section = (
                    "<h2>联网 AI 深度检测</h2><p>检测失败：{0}</p>".format(
                        html.escape(ai_result.error))
                )
        except Exception:
            pass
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

    plag_section = ""
    if plag is not None:
        plag_rows = "".join(
            "<tr><td>{0}</td><td>{1}</td><td>{2}</td><td>{3}</td><td>{4}</td><td>{5}</td></tr>".format(
                i, seg.line, html.escape(seg.source), seg.count,
                html.escape(seg.text.replace("\n", " ")[:80]),
                html.escape(seg.matched.replace("\n", " ")[:80]),
            )
            for i, seg in enumerate(plag.segments, 1)
        )
        if not plag_rows:
            plag_rows = '<tr><td colspan="6">未检测到重复片段。</td></tr>'
        plag_section = (
            "<h2>重复片段（文内重复检测）</h2>"
            "<table><tr><th>#</th><th>行</th><th>来源</th><th>重复/重合字数</th><th>重复文字</th><th>参考</th></tr>"
            "{0}</table>".format(plag_rows)
        )

    return HTML_TEMPLATE.format(
        time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        source=html.escape(source),
        score=stats["score"],
        grade=html.escape(stats["grade"]),
        chars=stats["chars"],
        total=stats["total"],
        density=stats["per_1000_chars"],
        plag_rate=plag.rate if plag is not None else 0.0,
        plag_level=html.escape(plag.level) if plag is not None else "-",
        plag_self=plag.self_rate if plag is not None else 0.0,
        plag_self_chars=plag.self_chars if plag is not None else 0,
        plag_common=plag.common_rate if plag is not None else 0.0,
        plag_common_chars=plag.common_chars if plag is not None else 0,
        plag_note=html.escape(plag.note) if plag is not None else "",
        cat_rows=cat_rows,
        finding_rows=finding_rows,
        ai_section=ai_section,
        plag_section=plag_section,
        body=build_highlight_html(text, findings),
    )
