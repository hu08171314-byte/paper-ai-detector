# -*- coding: utf-8 -*-
"""离线近似查重：检测文本重复度（自我重复 + 内置常见学术表述重合）。

设计说明
--------
真正的论文查重需要比对海量数据库（知网、Turnitin 等），本工具纯离线运行，
无法访问这些库。因此这里给出的是「重复度估算」，只覆盖两类可离线判定的重复：

  1. 自我重复：同一段连续文字在本文内出现多次（冗余、复制粘贴痕迹）。
  2. 公共语料重合：与内置「常见学术表述库」中高频句式的连续重合。

结果用于写作自查，明确不等同于正式数据库查重报告。

算法：中文习惯以「连续 N 字相同」判定重复，这里取 N=10。
规范化时忽略标点与空白，仅保留汉字 / 字母 / 数字（字母转小写），
并记录规范化字符到原文位置的映射，以便高亮定位。
"""

from collections import Counter
from dataclasses import dataclass, asdict

# 连续相同的字数阈值（放宽：需要更长的连续重合才判定为重复）
NGRAM_N = 12

# 内置常见学术表述库：广泛出现在论文中的通用句式（公共语料）。
# 命中仅表示「与高频通用表达重合」，不代表抄袭，需结合上下文判断。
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

# 查重率分级门槛（放宽）：rate < 15 → 低, 15 <= rate < 30 → 中, 否则 高
_LEVEL_BANDS = [(15, "低"), (30, "中")]

NOTE = (
    "离线近似查重：仅检测「文中自我重复」与「内置常见学术表述重合」，"
    "不能替代知网 / Turnitin 等数据库查重，结果仅供参考。"
)


@dataclass
class DupSegment:
    start: int
    end: int
    text: str
    source: str     # 公共语料 / 自我重复 / 混合重复
    matched: str    # 命中的参考文字或首次出现位置
    line: int

    def as_dict(self):
        return asdict(self)


@dataclass
class PlagResult:
    rate: float
    dup_chars: int
    total_chars: int
    by_source: dict
    segments: list
    level: str
    note: str = NOTE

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


def check_plagiarism(text, n=NGRAM_N, corpus=None):
    """检测文本重复度，返回 PlagResult。"""
    if corpus is None:
        corpus = COMMON_CORPUS

    clean, posmap = _normalize(text)
    total = len(clean)
    if total < n:
        return PlagResult(0.0, 0, total, {"公共语料": 0, "自我重复": 0}, [], "低")

    # 语料 n-gram → 示例句（用于展示命中来源）
    corpus_examples = {}
    for sent in corpus:
        cclean, _ = _normalize(sent)
        for i in range(len(cclean) - n + 1):
            corpus_examples.setdefault(cclean[i:i + n], sent)

    grams = [clean[i:i + n] for i in range(total - n + 1)]
    counts = Counter(grams)

    # 每个规范字符位置的重复来源
    labels = [None] * total
    examples = {}
    for i, g in enumerate(grams):
        if g in corpus_examples:
            lab, ex = "公共语料", corpus_examples[g]
        elif counts[g] > 1:
            # 自我重复：示例取该片段首次出现处的原文
            first_i = next(j for j in range(i + 1) if grams[j] == g)
            s, e = posmap[first_i], posmap[first_i + n - 1] + 1
            lab, ex = "自我重复", text[s:e]
        else:
            continue
        for k in range(i, i + n):
            labels[k] = lab
            examples[k] = ex

    # 合并连续被标记的区间
    segments = []
    k = 0
    while k < total:
        if labels[k] is None:
            k += 1
            continue
        j = k
        labs = set()
        while j < total and labels[j] is not None:
            labs.add(labels[j])
            j += 1
        start = posmap[k]
        end = posmap[j - 1] + 1
        source = labs.pop() if len(labs) == 1 else "混合重复"
        # 示例取区间内第一个有值的位置
        ex = next((examples[t] for t in range(k, j) if t in examples), "")
        segments.append(
            DupSegment(
                start=start,
                end=end,
                text=text[start:end],
                source=source,
                matched=ex,
                line=text.count("\n", 0, start) + 1,
            )
        )
        k = j

    dup_chars = sum(1 for x in labels if x is not None)
    rate = round(dup_chars / total * 100, 1) if total else 0.0
    by_source = {
        "公共语料": sum(1 for x in labels if x == "公共语料"),
        "自我重复": sum(1 for x in labels if x == "自我重复"),
    }
    return PlagResult(
        rate=rate,
        dup_chars=dup_chars,
        total_chars=total,
        by_source=by_source,
        segments=segments,
        level=_level_of(rate),
    )


def summary_lines(plag):
    """查重率摘要行，供报告复用。"""
    return [
        "查重率（离线估算）：{0}% — {1}".format(plag.rate, plag.level),
        "重复字数：{0} / {1}    公共语料重合：{2} 字    自我重复：{3} 字".format(
            plag.dup_chars,
            plag.total_chars,
            plag.by_source.get("公共语料", 0),
            plag.by_source.get("自我重复", 0),
        ),
        "说明：{0}".format(plag.note),
    ]
