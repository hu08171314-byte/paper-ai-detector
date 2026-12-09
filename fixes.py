# -*- coding: utf-8 -*-
"""自动修改方案生成。

原则（遵循学术润色安全边界）：
  1. 只对表达层做确定性替换：冗余词、语义重复、纯套话引导语。
  2. 不改数字、引用、单位、方法身份、结果方向、因果强度、必要限定。
  3. 无法安全自动替换的，给出文字建议，交由作者判断，不擅自改写。
"""

# 高确定性替换表：命中文本 -> 替换文本（"" 表示删除）
# 仅收录替换后必然通顺、且不改变事实的表达
SAFE_REPLACEMENTS = {
    # 绝对化形容词 -> 平实词
    "准确无误": "准确",
    "至关重要": "重要",
    "极其重要": "重要",
    "必不可少的": "必要",
    "必不可缺": "必要",
    # 语义重复
    "提前预订": "预订",
    "亲眼目睹": "目睹",
    "共同合作": "合作",
    "相互交流": "交流",
    "免费赠送": "赠送",
    "过分要求": "苛求",
    # 原因重复
    "的原因是由于": "的原因是",
    "原因在于由于": "原因在于",
    "原因是由于": "原因是",
    # 纯套话引导语（删除后句子仍通顺）
    "众所周知": "",
    "不难发现": "",
    "不难看出": "",
    "总而言之": "",
    "总的来说": "",
    "总体而言": "",
    "值得注意的是": "",
    "值得指出的是": "",
    "值得注意的是，": "",
    # 顺序词与总结词不自动删除：删掉「首先/其次/最后」会打乱论证顺序，
    # 「最后，我们做了稳健性检验」删成「我们做了…」还会改变时间关系。
    # 这几项只给建议，由作者决定是否保留。
    # 目的句 / 套话动词的确定性收紧改写（不改变研究对象与结论）
    "本文旨在探讨": "本文研究",
    "本文旨在研究": "本文研究",
    "本文旨在分析": "本文分析",
    "本文探讨了": "本文研究",
    "发挥了重要作用": "产生了影响",
    "发挥了关键作用": "产生了影响",
    "起到了重要作用": "产生了影响",
    "做出重要贡献": "提供了参考",
    "作出重要贡献": "提供了参考",
}

# 这些删除类词后面若紧跟逗号，删除时一并去掉，避免句首残留标点
TRAILING_PUNCT = "，,、："


def build_plan(finding, text):
    """为一处命中生成修改方案。

    返回 (plan_text, auto_replace)：
      plan_text   批注中展示的方案文字
      auto_replace (start, end, new_text) 或 None（表示不自动替换）
    """
    old = finding.text
    start, end = finding.start, finding.end

    if old in SAFE_REPLACEMENTS:
        new = SAFE_REPLACEMENTS[old]
        if new == "":
            # 删除类：连带紧跟的逗号，避免留下句首标点
            delete_end = end
            while delete_end < len(text) and text[delete_end] in TRAILING_PUNCT:
                delete_end += 1
            shown = old + ("，" if delete_end > end and text[end] == "，" else "")
            return (
                '自动修改：删去"{0}"。'.format(shown),
                (start, delete_end, ""),
            )
        return (
            '自动修改：将"{0}"改为"{1}"。'.format(old, new),
            (start, end, new),
        )

    # 无法安全自动替换：给出文字建议，不擅改原文
    return (
        "修改建议：{0}".format(finding.suggestion),
        None,
    )


def build_all_plans(text, findings):
    """批量生成方案，返回 [(finding, plan_text, auto_replace), ...]。"""
    plans = []
    for f in findings:
        plan_text, auto_replace = build_plan(f, text)
        plans.append((f, plan_text, auto_replace))
    return plans


def apply_replacements(text, plans):
    """把可自动替换的方案应用到文本，返回 (修改后文本, 改动列表)。

    只应用 auto_replace 非 None 的方案，从前往后用累计偏移保持位置有效。
    改动列表元素：(start, end, 原文, 改文, finding, new_start, new_end)
    其中 new_start/new_end 是改动在「修改后文本」中的精确位置。
    """
    changes = []
    result = text
    applied = [(p[2][0], p[2][1], p[2][2], p[0]) for p in plans if p[2] is not None]
    applied.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    offset = 0
    for start, end, new, finding in applied:
        ns = start + offset
        ne = ns + len(new)
        old_text = text[start:end]
        result = result[:ns] + new + result[ns + (end - start):]
        offset += len(new) - (end - start)
        changes.append((start, end, old_text, new, finding, ns, ne))
    return result, changes
