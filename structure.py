# -*- coding: utf-8 -*-
"""结构性指标：词表看不出来的“机器写法”。

规则命中看的是“这句话说得空”，结构指标看的是“整篇节奏太齐”：
真人写作句子长短参差、段落长短不齐、句首很少反复用同一批连接词；
生成文本往往反过来——句长集中、段落等长、每段都以“此外/因此/首先”起头。

这里只做“提示”，不当作证据：命中阈值只说明文本节奏异常，不等于 AI 生成。
"""

import math
import re

# 句子切分：中文句末与分号
_SENT_SPLIT = re.compile(r"[。！？!?；;]+")
# 段落切分：空行；没有空行时退回单换行
_PARA_SPLIT = re.compile(r"\n\s*\n")

# 句首常见连接词/过渡词
_CONNECTORS = (
    "然而", "此外", "因此", "同时", "首先", "其次", "再次", "最后", "总之", "综上",
    "值得注意", "总的来说", "总体而言", "换言之", "另一方面", "由此可见", "可见",
    "进一步", "与此同时", "不仅如此", "更重要的是",
)

# 指标所需的最小样本量：太短算不出节奏
MIN_SENTENCES = 6
MIN_PARAGRAPHS = 4
MIN_CHARS = 150

# 阈值（按人写段落与生成段落实测标定）
SENT_CV_LIMIT = 0.33        # 句长变异系数低于此值：句子长短过于齐整
PARA_CV_LIMIT = 0.18        # 段落长度变异系数低于此值：段落像是等长切出来的
CONNECTOR_RATIO_LIMIT = 0.40  # 句首连接词占比高于此值：过渡词堆叠
NGRAM_REPEAT_LIMIT = 0.10   # 4-gram 重复占比高于此值：句式自我复读
NGRAM_N = 4

# 多个红旗同时出现才扣分，单个红旗只是提示
PENALTY_PER_EXTRA_FLAG = 6.0
MAX_PENALTY = 18.0


def _cv(values):
    """变异系数 = 标准差 / 均值；样本不足或均值为 0 时返回 None。"""
    if len(values) < 2:
        return None
    mean = sum(values) / len(values)
    if mean <= 0:
        return None
    var = sum((v - mean) ** 2 for v in values) / len(values)
    return math.sqrt(var) / mean


def _sentences(text):
    parts = _SENT_SPLIT.split(text)
    return [p.strip() for p in parts if len(p.strip()) >= 4]


def _paragraphs(text):
    parts = _PARA_SPLIT.split(text)
    parts = [p.strip() for p in parts if len(p.strip()) >= 20]
    if len(parts) >= 2:
        return parts
    # 没写空行的文档：按单换行切，至少能看出段落参差
    parts = [p.strip() for p in text.split("\n") if len(p.strip()) >= 20]
    return parts


def _ngram_repeat(text):
    """4-gram 重复占比：重复出现的 4 字片段 / 全部片段。"""
    clean = re.sub(r"[\s，。；：、！？（）()“”\"'‘’—…·,.;:!?]", "", text)
    if len(clean) < NGRAM_N * 4:
        return None
    grams = [clean[i:i + NGRAM_N] for i in range(len(clean) - NGRAM_N + 1)]
    seen = set()
    repeat = 0
    for g in grams:
        if g in seen:
            repeat += 1
        else:
            seen.add(g)
    return repeat / float(len(grams))


def analyze_structure(text):
    """返回结构指标、红旗与建议扣分。

    dict 字段：
      available  样本是否足够计算
      metrics    指标原始值（句长 CV、段落 CV、连接词占比、4-gram 重复率）
      counts     句数、段数、字符数
      flags      命中阈值的红旗说明（0-4 条）
      penalty    建议从总分里扣掉的分（0 / 4 / 8 / 12）
    """
    chars = len(re.sub(r"\s", "", text))
    result = {
        "available": False,
        "metrics": {},
        "counts": {"sentences": 0, "paragraphs": 0, "chars": chars},
        "flags": [],
        "penalty": 0.0,
    }

    if chars < MIN_CHARS:
        return result

    sentences = _sentences(text)
    paragraphs = _paragraphs(text)
    sent_lens = [len(s) for s in sentences]
    para_lens = [len(p) for p in paragraphs]

    sent_cv = _cv(sent_lens) if len(sentences) >= MIN_SENTENCES else None
    para_cv = _cv(para_lens) if len(paragraphs) >= MIN_PARAGRAPHS else None
    repeat = _ngram_repeat(text)

    starts = [s[:4] for s in sentences]
    connector_hits = sum(1 for s in sentences if s.startswith(_CONNECTORS))
    connector_ratio = (connector_hits / float(len(sentences))) if sentences else None

    result["counts"] = {
        "sentences": len(sentences),
        "paragraphs": len(paragraphs),
        "chars": chars,
    }
    result["metrics"] = {
        "sentence_cv": None if sent_cv is None else round(sent_cv, 3),
        "paragraph_cv": None if para_cv is None else round(para_cv, 3),
        "connector_ratio": None if connector_ratio is None else round(connector_ratio, 3),
        "ngram_repeat": None if repeat is None else round(repeat, 3),
        "avg_sentence_len": round(sum(sent_lens) / len(sent_lens), 1) if sent_lens else None,
    }
    result["available"] = sent_cv is not None or connector_ratio is not None

    flags = result["flags"]
    if sent_cv is not None and sent_cv < SENT_CV_LIMIT:
        flags.append(
            "句长过于齐整：变异系数 {0}（低于 {1}），句子读起来像同一长度切出来的".format(
                round(sent_cv, 2), SENT_CV_LIMIT))
    if para_cv is not None and para_cv < PARA_CV_LIMIT:
        flags.append(
            "段落长短雷同：变异系数 {0}（低于 {1}），段落像是等长排布".format(
                round(para_cv, 2), PARA_CV_LIMIT))
    if connector_ratio is not None and connector_ratio > CONNECTOR_RATIO_LIMIT:
        flags.append(
            "{0}% 的句子以连接词开头（阈值 {1}%），过渡词密度偏高".format(
                int(connector_ratio * 100), int(CONNECTOR_RATIO_LIMIT * 100)))
    if repeat is not None and repeat > NGRAM_REPEAT_LIMIT:
        flags.append(
            "4 字片段重复率 {0}%（阈值 {1}%），句式自我复读明显".format(
                round(repeat * 100, 1), int(NGRAM_REPEAT_LIMIT * 100)))

    # 单条红旗只提示不扣分：结构异常在真人写作里也会偶发（如方法部分刻意工整）
    if len(flags) >= 2:
        result["penalty"] = min(MAX_PENALTY, PENALTY_PER_EXTRA_FLAG * (len(flags) - 1))

    return result
