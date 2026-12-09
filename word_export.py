# -*- coding: utf-8 -*-
"""导出带 Word 批注的审阅稿与修改稿。

- 批注版：原文不动，每处命中挂 Word 批注，写明分类、等级、原因、具体修改方案。
- 修改稿：自动应用可安全替换的方案，并在改动处挂批注说明改了什么。
"""

from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

from fixes import build_all_plans, apply_replacements
from rules import LEVEL_LABEL

AUTHOR = "AI味检测器"
INITIALS = "AI"


def _base_doc(title, subtitle):
    doc = Document()
    # 正文字体
    style = doc.styles["Normal"]
    style.font.name = "Microsoft YaHei"
    style.font.size = Pt(11)
    try:
        style.element.rPr.rFonts.set(
            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia",
            "Microsoft YaHei",
        )
    except Exception:
        pass

    h = doc.add_heading(title, level=0)
    h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(subtitle)
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)
    doc.add_paragraph()
    return doc


def _stat_line(stats):
    line = (
        "来源：{0}    评分：{1}/100（{2}）    问题：{3} 处    字符数：{4}".format(
            stats.get("source", "输入文本"),
            stats["score"],
            stats["grade"],
            stats["total"],
            stats["chars"],
        )
    )
    if "plag_rate" in stats:
        line += "    文内重复度：{0}%（{1}）· 自我重复 {2}% · 常见表述 {3}%".format(
            stats["plag_rate"], stats.get("plag_level", ""),
            stats.get("plag_self_rate", 0), stats.get("plag_common_rate", 0),
        )
    return line


def _comment_body(finding, plan_text, with_original=True):
    lines = [
        "[{0}级·{1}] 规则 {2}".format(
            LEVEL_LABEL[finding.level], finding.category, finding.rule_id
        ),
    ]
    if with_original:
        lines.append("原文：{0}".format(finding.text.replace("\n", " ")))
    lines.append("原因：{0}".format(finding.why))
    lines.append(plan_text)
    return "\n".join(lines)


def _split_paragraphs(text):
    """按换行切段，返回 [(段文本, 段首偏移)]。"""
    paras = []
    pos = 0
    for line in text.split("\n"):
        paras.append((line, pos))
        pos += len(line) + 1
    return paras


def export_annotated(text, findings, stats, output_path, source="输入文本"):
    """导出批注版：原文不动，命中处挂 Word 批注。"""
    stats = dict(stats)
    stats["source"] = source
    plans = build_all_plans(text, findings)

    doc = _base_doc("论文 AI 味检测 · 批注审阅稿", _stat_line(stats))
    note = doc.add_paragraph()
    r = note.add_run(
        "说明：本文保留原文，彩色高亮处为检测到的 AI 味表达，右侧批注给出具体修改方案。"
        "所有方案仅涉及表达层，请结合上下文决定是否采纳。"
    )
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)

    # 按段落组织命中
    para_spans = _split_paragraphs(text)
    for p_text, p_start in para_spans:
        para = doc.add_paragraph()
        if not p_text:
            continue
        cursor = 0
        # 找落在当前段落内的命中
        local = []
        for f in findings:
            s = max(f.start, p_start)
            e = min(f.end, p_start + len(p_text))
            if s < e:
                local.append((s - p_start, e - p_start, f))
        local.sort(key=lambda x: x[0])

        for s, e, f in local:
            if s > cursor:
                para.add_run(p_text[cursor:s])
            run = para.add_run(p_text[s:e])
            run.font.color.rgb = RGBColor(0xB0, 0x30, 0x30)
            plan = next((pl for fd, pl, _ in plans if fd is f), "")
            doc.add_comment(
                [run],
                text=_comment_body(f, plan),
                author=AUTHOR,
                initials=INITIALS,
            )
            cursor = e
        if cursor < len(p_text):
            para.add_run(p_text[cursor:])

    doc.save(output_path)
    return output_path


def export_revised(text, findings, stats, output_path, source="输入文本"):
    """导出修改稿：应用安全替换，改动处挂批注说明。"""
    stats = dict(stats)
    stats["source"] = source
    plans = build_all_plans(text, findings)
    revised, changes = apply_replacements(text, plans)

    doc = _base_doc("论文 AI 味检测 · 自动修改稿", _stat_line(stats))
    note = doc.add_paragraph()
    r = note.add_run(
        "说明：本稿已自动应用 {0} 处安全修改（去套话、去冗余、去绝对化用词），"
        "彩色高亮处为改动位置，批注说明原文与改文。数字、引用、结论、因果方向均未改动，"
        "未自动替换的表达请查看批注版审阅稿自行决定。".format(len(changes))
    )
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor(0x1F, 0x6B, 0x37)

    # 用改动在修订文本中的精确位置 (new_start, new_end) 定位
    local_all = []
    for change in changes:
        old, new, finding, ns, ne = change[2], change[3], change[4], change[5], change[6]
        if ne > ns:  # 删除类改动不在文本中，不挂批注
            local_all.append((ns, ne, old, new, finding))
    local_all.sort(key=lambda x: x[0])

    para_spans = _split_paragraphs(revised)
    change_idx = 0
    for p_text, p_start in para_spans:
        para = doc.add_paragraph()
        if not p_text:
            continue
        cursor = 0
        local = []
        while change_idx < len(local_all):
            ns, ne, old, new, finding = local_all[change_idx]
            if ns >= p_start + len(p_text):
                break
            if ne <= p_start:
                change_idx += 1
                continue
            s = max(ns, p_start) - p_start
            e = min(ne, p_start + len(p_text)) - p_start
            if e > s:
                local.append((s, e, old, new, finding))
            change_idx += 1
        local.sort(key=lambda x: x[0])

        for s, e, old, new, finding in local:
            if s < cursor:
                continue
            if s > cursor:
                para.add_run(p_text[cursor:s])
            run = para.add_run(p_text[s:e])
            run.font.color.rgb = RGBColor(0x1F, 0x6B, 0x37)
            doc.add_comment(
                [run],
                text="自动修改：原文\"{0}\" → 改为\"{1}\"\n原因：{2}".format(
                    old or "（空）", new, finding.why
                ),
                author=AUTHOR,
                initials=INITIALS,
            )
            cursor = e
        if cursor < len(p_text):
            para.add_run(p_text[cursor:])

    doc.save(output_path)
    return output_path, revised, changes
