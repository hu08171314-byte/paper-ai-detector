# -*- coding: utf-8 -*-
"""报告生成：控制台输出、Markdown 报告、HTML 报告。"""

import html
from datetime import datetime

from analyzer import build_highlight_html, summary_lines
from rules import CATEGORY_ORDER, LEVEL_LABEL
from plagiarism import summary_lines as plag_summary_lines
from webcheck import summary_lines as web_summary_lines


def print_console(text, findings, stats, show_text=True, color=True, plag=None, web=None):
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
                print(
                    "    - 第{0}行 [{1}] {2}".format(
                        seg.line, seg.source, seg.text.replace("\n", " ")[:40]
                    )
                )
    if web is not None:
        print("-" * 64)
        for line in web_summary_lines(web):
            print(clean(line))
        if web.hits:
            print("  网络命中片段（前 10 处）：")
            for h in web.hits[:10]:
                print(
                    "    - 第{0}行 相似度 {1}  {2}  《{3}》".format(
                        h.line, round(h.similarity, 2),
                        h.snippet.replace("\n", " ")[:30],
                        h.title[:30],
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


def markdown_report(text, findings, stats, source="输入文本", plag=None, web=None):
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
            "- 查重率（离线估算）：**{0}% — {1}**".format(plag.rate, plag.level),
            "- 重复字数：{0}/{1}（公共语料 {2} 字 / 自我重复 {3} 字）".format(
                plag.dup_chars, plag.total_chars,
                plag.by_source.get("公共语料", 0), plag.by_source.get("自我重复", 0),
            ),
        ]
    if plag is not None:
        lines += ["", "> 查重说明：{0}".format(plag.note)]
    if web is not None:
        state = "联网" if web.online else "离线兜底（未联网）"
        lines += [
            "",
            "- 网络重合度（{0}）：**{1}%**  命中片段 {2}/{3}".format(
                state, web.rate, web.hit_snippets, web.total_snippets
            ),
            "> {0}".format(web.note),
        ]
    lines += [
        "",
        "## 统计概览",
        "",
        "| 分类 | 数量 |",
        "| --- | ---: |",
    ]
    for cat in CATEGORY_ORDER:
        lines.append("| {0} | {1} |".format(cat, stats["by_category"][cat]))

    structure = stats.get("structure") or {}
    if structure.get("flags"):
        m = structure["metrics"]
        lines += ["", "## 结构指标（整篇节奏，非单句问题）", ""]
        pairs = [
            ("句长变异系数", m.get("sentence_cv"), 0.33, "偏低说明句子长短过于齐整"),
            ("段落长度变异系数", m.get("paragraph_cv"), 0.18, "偏低说明段落像等长切分"),
            ("句首连接词占比", m.get("connector_ratio"), 0.40, "偏高说明过渡词堆叠"),
            ("4 字片段重复率", m.get("ngram_repeat"), 0.10, "偏高说明句式自我复读"),
        ]
        lines.append("| 指标 | 实测 | 参考阈值 | 说明 |")
        lines.append("| --- | ---: | ---: | --- |")
        for name, value, limit, note in pairs:
            shown = "—" if value is None else value
            lines.append("| {0} | {1} | {2} | {3} |".format(name, shown, limit, note))
        lines += ["", "命中项："]
        for note in structure["flags"]:
            lines.append("- {0}".format(note))
        if structure["penalty"]:
            lines.append("- 结构异常共 {0} 项，已从评分中扣 {1} 分".format(
                len(structure["flags"]), structure["penalty"]))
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
    # 查重重复片段
    if plag is not None and plag.segments:
        lines += ["", "## 重复片段（查重）", ""]
        lines += [
            "| # | 行 | 来源 | 重复文字 | 命中参考 |",
            "| ---: | ---: | --- | --- | --- |",
        ]
        for i, seg in enumerate(plag.segments, 1):
            hit = seg.text.replace("\n", " ").replace("|", "\\|")
            ref = seg.matched.replace("\n", " ").replace("|", "\\|")
            lines.append(
                "| {0} | {1} | {2} | {3} | {4} |".format(
                    i, seg.line, seg.source, hit[:60], ref[:60]
                )
            )
    # 联网命中片段
    if web is not None and web.hits:
        lines += ["", "## 网络命中片段（联网查重）", ""]
        lines += [
            "| # | 行 | 相似度 | 片段 | 命中标题 | 链接 |",
            "| ---: | ---: | ---: | --- | --- | --- |",
        ]
        for i, h in enumerate(web.hits, 1):
            snip = h.snippet.replace("\n", " ").replace("|", "\\|")
            title = h.title.replace("|", "\\|")
            lines.append(
                "| {0} | {1} | {2} | {3} | {4} | {5} |".format(
                    i, h.line, round(h.similarity, 2), snip[:40], title[:40], h.url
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
<p class="meta">字符数：{chars}　|　问题总数：{total}（每千字 {density}）　|　查重率（离线估算）：<b>{plag_rate}% — {plag_level}</b></p>
<p class="meta">{plag_note}</p>
<h2>统计概览</h2>
<table><tr><th>分类</th><th>数量</th></tr>{cat_rows}</table>
<h2>问题清单</h2>
<table><tr><th>#</th><th>行</th><th>等级</th><th>分类</th><th>命中文本</th><th>建议</th></tr>{finding_rows}</table>
{plag_section}
<h2>原文（问题已标注）</h2>
<pre>{body}</pre>
</body></html>"""


def html_report(text, findings, stats, source="输入文本", plag=None, web=None):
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
            "<tr><td>{0}</td><td>{1}</td><td>{2}</td><td>{3}</td><td>{4}</td></tr>".format(
                i, seg.line, html.escape(seg.source),
                html.escape(seg.text.replace("\n", " ")[:80]),
                html.escape(seg.matched.replace("\n", " ")[:80]),
            )
            for i, seg in enumerate(plag.segments, 1)
        )
        if not plag_rows:
            plag_rows = '<tr><td colspan="5">未检测到重复片段。</td></tr>'
        plag_section = (
            "<h2>重复片段（查重）</h2>"
            "<table><tr><th>#</th><th>行</th><th>来源</th><th>重复文字</th><th>命中参考</th></tr>"
            "{0}</table>".format(plag_rows)
        )

    web_section = ""
    if web is not None and web.hits:
        web_rows = "".join(
            "<tr><td>{0}</td><td>{1}</td><td>{2}</td><td>{3}</td><td>{4}</td><td>{5}</td></tr>".format(
                i, h.line, round(h.similarity, 2),
                html.escape(h.snippet.replace("\n", " ")[:40]),
                html.escape(h.title[:40]),
                html.escape(h.url),
            )
            for i, h in enumerate(web.hits, 1)
        )
        web_section = (
            "<h2>网络命中片段（联网查重）</h2>"
            "<table><tr><th>#</th><th>行</th><th>相似度</th><th>片段</th><th>命中标题</th><th>链接</th></tr>"
            "{0}</table>".format(web_rows)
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
        plag_note=html.escape(plag.note) if plag is not None else "",
        cat_rows=cat_rows,
        finding_rows=finding_rows,
        plag_section=plag_section + web_section,
        body=build_highlight_html(text, findings),
    )
