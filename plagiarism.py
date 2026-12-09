# -*- coding: utf-8 -*-
"""文内重复检测：只做两件事，不做全网/全库比对。

功能边界（重要）
----------------
本模块 **不与任何他人论文、数据库或网络资源比对**。它只检测两类问题：

  1. 自我重复（self duplication）
     同一段文字在本文内部重复出现。统计口径为「冗余副本」——
     即首次出现保留，之后每多出现一次算一个冗余副本。
     这个数字等于「把重复内容删掉能缩减的篇幅」，可直接指导精简。

  2. 常见学术表述重合（common phrasing overlap）
     与内置的「常见学术表述库」中的高频通用句式重合。
     这类句式本身几乎存在于所有论文中，属于套话而非抄袭，
     但会显著加重 AI 味，应当改写。

两类互斥：公共表述优先归入第 2 类，其余冗余副本归入第 1 类。
因此「合计重复度 = 自我重复率 + 常见表述重合率」，数字不会重复计算。

算法：中文习惯以「连续 N 字相同」判定重复，这里取 N=10。
规范化时忽略标点与空白，仅保留汉字 / 字母 / 数字（字母转小写），
并记录规范化字符到原文位置的映射，以便高亮定位。
"""

from collections import Counter
from dataclasses import dataclass, asdict

# 连续相同的字数阈值
NGRAM_N = 10

# 内置常见学术表述库：广泛出现在各类论文中的通用句式（公共语料）。
# 命中仅表示「用了通用套话」，不代表抄袭，但说明该处缺少个人化表达。
COMMON_CORPUS = [
    "随着社会的不断发展，人们对这一问题越来越重视",
    "随着科学技术的不断进步，相关研究取得了丰硕的成果",
    "随着人工智能技术的不断发展，其在教育领域的应用日益广泛",
    "在当今社会背景下，这一问题具有重要的现实意义",
    "众所周知，这一现象已经引起了广泛关注",
    "国内外学者对该问题进行了大量深入的研究",
    "然而，现有研究仍存在一些不足之处",
    "本文旨在探讨这一因素的影响机制与作用路径",
    "本研究选取相关样本作为研究对象",
    "实验结果表明，该方法具有显著的优势",
    "研究结果显示，实验组的表现明显优于对照组",
    "相关数据表明，该因素对结果具有显著影响",
    "通过对数据的分析可以发现，两者之间存在一定的相关性",
    "首先，系统能够根据学生的答题情况进行个性化推荐",
    "其次，它可以为学生提供及时的反馈与指导",
    "最后，系统还能够生成详细的学习报告",
    "研究发现，实验组成绩显著高于对照组",
    "这说明该方法在实际应用中具有良好的效果",
    "综上所述，本研究得出以下主要结论",
    "综上所述，随着技术的进一步成熟，这一领域将迎来新的发展机遇",
    "为教育事业的发展做出重要贡献",
    "个性化学习具有重要意义",
    "智能导学系统对学习效果的影响",
    "本文将理论分析与实证研究相结合",
    "本研究具有一定的理论意义和实际应用价值",
    "未来研究可以进一步探讨这一问题",
    "由于时间和条件的限制，本研究仍存在一定不足",
    "希望能够为后续研究提供一定的参考和借鉴",
    "该方法在准确性和效率方面均有较好的表现",
    "与其他方法相比，该方法具有更高的可靠性",
]

_LEVEL_BANDS = [(10, "低"), (25, "中")]  # rate < 10 → 低, <25 → 中, 否则 高

NOTE = (
    "本指标只检测「本文内自我重复」与「与内置常见学术表述库的重合」，"
    "不与他人论文、数据库或网络资源比对，因此不是知网 / Turnitin 那类全网查重。"
    "自我重复率反映可精简的冗余篇幅，常见表述重合率反映套话占比。"
)

SCOPE = "文内重复检测（自我重复 + 常见学术表述重合）"

SRC_COMMON = "常见表述"
SRC_SELF = "自我重复"
SRC_MIXED = "自我重复+常见表述"


@dataclass
class DupSegment:
    start: int          # 原文起始下标
    end: int            # 原文结束下标（不含）
    text: str           # 原文片段
    source: str         # 常见表述 / 自我重复 / 混合
    matched: str        # 命中的参考（公共语料原句 / 首次出现处的原文）
    line: int           # 所在行号
    ref_line: int       # 首次出现行号（自我重复时有效）
    count: int          # 冗余副本数 / 命中句式数
    ai_hit: bool = False  # 该片段是否同时命中 AI 味规则库

    def as_dict(self):
        return asdict(self)


@dataclass
class PlagResult:
    rate: float          # 合计重复度（自我重复 + 常见表述）
    self_rate: float     # 自我重复率（冗余副本占比）
    common_rate: float   # 常见学术表述重合率
    dup_chars: int       # 重复字数合计
    self_chars: int      # 自我重复字数（冗余副本）
    common_chars: int    # 常见表述重合作字数
    total_chars: int
    by_source: dict
    segments: list
    level: str
    note: str = NOTE
    scope: str = SCOPE

    def as_dict(self):
        return asdict(self)


def _is_keep(ch):
    return ("\u4e00" <= ch <= "\u9fff") or ("a" <= ch <= "z") or \
           ("A" <= ch <= "Z") or ("0" <= ch <= "9")


def _normalize(text):
    """返回 (规范化字符串, 每个规范字符对应的原文下标)。"""
    chars, posmap = [], []
    for i, ch in enumerate(text):
        if not _is_keep(ch):
            continue
        if "A" <= ch <= "Z":
            ch = ch.lower()
        chars.append(ch)
        posmap.append(i)
    return "".join(chars), posmap


def _level_of(rate):
    for band, label in _LEVEL_BANDS:
        if rate < band:
            return label
    return "高"


def _merge_intervals(intervals):
    """合并重叠或相邻的区间 [(start, end, payload), ...] → 合并后的列表。"""
    if not intervals:
        return []
    ordered = sorted(intervals, key=lambda x: (x[0], -x[1]))
    merged = [list(ordered[0])]
    for start, end, payload in ordered[1:]:
        if start <= merged[-1][1]:
            if end > merged[-1][1]:
                merged[-1][1] = end
                if payload is not None:
                    merged[-1][2] = payload
        else:
            merged.append([start, end, payload])
    return [tuple(m) for m in merged]


def check_plagiarism(text, n=NGRAM_N, corpus=None, findings=None):
    """检测文内重复度，返回 PlagResult。

    findings: 可选的 AI 味命中列表，用于标注「该重复片段同时命中 AI 味规则」。
    """
    if corpus is None:
        corpus = COMMON_CORPUS

    clean, posmap = _normalize(text)
    total = len(clean)
    if total < n:
        return PlagResult(
            0.0, 0.0, 0.0, 0, 0, 0, total,
            {SRC_COMMON: 0, SRC_SELF: 0}, [], "低",
        )

    # ---- 语料 n-gram → 示例句（用于展示命中来源）----
    corpus_examples = {}
    for sent in corpus:
        cclean, _ = _normalize(sent)
        for i in range(len(cclean) - n + 1):
            corpus_examples.setdefault(cclean[i:i + n], sent)

    grams = [clean[i:i + n] for i in range(total - n + 1)]
    counts = Counter(grams)

    # 每个 n-gram 的首次出现下标
    first_idx = {}
    for i, g in enumerate(grams):
        if g not in first_idx:
            first_idx[g] = i

    # ---- 逐字符标记：常见表述优先 ----
    labels = [None] * total          # 'common' / 'self'
    examples = [None] * total        # 命中参考文本
    common_intervals = []
    for i, g in enumerate(grams):
        if g not in corpus_examples:
            continue
        sent = corpus_examples[g]
        common_intervals.append((i, i + n, sent))
        for k in range(i, i + n):
            if labels[k] is None:
                labels[k] = "common"
                examples[k] = sent

    # ---- 自我重复：只取「首次之后」的冗余副本 ----
    self_copies = []   # (起点, 终点, gram)
    for i, g in enumerate(grams):
        if counts[g] > 1 and first_idx[g] < i:
            self_copies.append((i, i + n, g))
    self_merged = _merge_intervals(self_copies)

    # 冗余副本覆盖计数（用于计算重复次数）
    copy_hits = [0] * total
    for s, e, _g in self_copies:
        for k in range(s, e):
            copy_hits[k] += 1

    for s, e, _g in self_merged:
        for k in range(s, e):
            if labels[k] is None:
                labels[k] = "self"

    # ---- 生成片段 ----
    segments = []
    for s, e, payload in self_merged:
        start = posmap[s]
        end = posmap[e - 1] + 1
        copies = max(copy_hits[s:e]) if e > s else 1
        ref = payload or ""
        ref_line = 0
        if ref:
            g = payload
            fi = first_idx.get(g)
            if fi is not None:
                ref_line = text.count("\n", 0, posmap[fi]) + 1
        segments.append(
            DupSegment(
                start=start, end=end, text=text[start:end],
                source=SRC_SELF, matched=ref, line=text.count("\n", 0, start) + 1,
                ref_line=ref_line, count=copies,
            )
        )

    for s, e, sent in _merge_intervals(common_intervals):
        start = posmap[s]
        end = posmap[e - 1] + 1
        hits = sum(1 for x in common_intervals if x[0] >= s and x[0] < e)
        segments.append(
            DupSegment(
                start=start, end=end, text=text[start:end],
                source=SRC_COMMON, matched=sent, line=text.count("\n", 0, start) + 1,
                ref_line=0, count=hits,
            )
        )

    # 合并同起点相邻区间（同一段既自我重复又含常见表述时标为混合）
    segments.sort(key=lambda x: (x.start, x.end))
    merged_segments = []
    for seg in segments:
        if merged_segments and seg.start < merged_segments[-1].end:
            prev = merged_segments[-1]
            if prev.source != seg.source:
                merged_segments[-1] = DupSegment(
                    start=prev.start, end=max(prev.end, seg.end),
                    text=text[prev.start:max(prev.end, seg.end)],
                    source=SRC_MIXED, matched=prev.matched,
                    line=prev.line, ref_line=prev.ref_line,
                    count=prev.count + seg.count, ai_hit=prev.ai_hit,
                )
                continue
        merged_segments.append(seg)

    # ---- 统计 ----
    self_chars = sum(1 for x in labels if x == "self")
    common_chars = sum(1 for x in labels if x == "common")
    dup_chars = self_chars + common_chars
    rate = round(dup_chars / total * 100, 1) if total else 0.0
    self_rate = round(self_chars / total * 100, 1) if total else 0.0
    common_rate = round(common_chars / total * 100, 1) if total else 0.0

    # ---- 标注同时命中 AI 味规则的片段 ----
    if findings:
        for seg in merged_segments:
            for f in findings:
                if f.start < seg.end and seg.start < f.end:
                    seg.ai_hit = True
                    break

    return PlagResult(
        rate=rate,
        self_rate=self_rate,
        common_rate=common_rate,
        dup_chars=dup_chars,
        self_chars=self_chars,
        common_chars=common_chars,
        total_chars=total,
        by_source={SRC_COMMON: common_chars, SRC_SELF: self_chars},
        segments=merged_segments,
        level=_level_of(rate),
    )


def summary_lines(plag):
    """重复度摘要行，供报告复用。"""
    return [
        "文内重复检测（自我重复 + 常见学术表述重合）：{0}% — {1}".format(plag.rate, plag.level),
        "  · 自我重复率：{0}%（{1} 字，可精简的冗余篇幅）".format(
            plag.self_rate, plag.self_chars),
        "  · 常见表述重合率：{0}%（{1} 字，通用套话占比）".format(
            plag.common_rate, plag.common_chars),
        "  · 统计字数：{0}    重复字数合计：{1}".format(plag.total_chars, plag.dup_chars),
        "说明：{0}".format(plag.note),
    ]
