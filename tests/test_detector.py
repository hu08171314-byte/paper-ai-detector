# -*- coding: utf-8 -*-
"""简单自测：不依赖 pytest，直接运行 python tests/test_detector.py。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from analyzer import analyze  # noqa: E402
from plagiarism import check_plagiarism  # noqa: E402


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)


def main():
    # 1. 干净文本不应命中
    findings, stats = analyze("实验组正确率为 87.3%，对照组为 72.1%。")
    check(stats["total"] == 0, "干净文本无命中")

    # 2. 典型套话应命中
    findings, stats = analyze("随着社会的不断发展，个性化学习具有重要意义。")
    cats = {f.category for f in findings}
    check("套话空泛" in cats, "套话命中：随着…不断发展 / 重要意义")

    # 3. 翻译腔应命中
    findings, stats = analyze("本研究对数据进行了分析，并做出了相应贡献。")
    cats = {f.category for f in findings}
    check("翻译腔" in cats, "翻译腔命中：进行了分析 / 做出了贡献")

    # 4. 冗余表达应命中
    findings, stats = analyze("该结果准确无误，其原因是由于样本量不足。")
    cats = {f.category for f in findings}
    check("冗余表达" in cats, "冗余表达命中：准确无误 / 原因是由于")

    # 5. 评分应在合理范围
    findings, stats = analyze("众所周知，随着技术的不断发展，本研究具有重要意义。综上所述，将发挥重要作用。")
    check(0 <= stats["score"] <= 100, "评分在 0-100 之间：{0}".format(stats["score"]))
    check(stats["total"] > 0, "问题文本评分 {0}，共 {1} 处".format(stats["score"], stats["total"]))

    # 6. 行号正确
    findings, stats = analyze("第一行正常。\n随着社会发展，具有重要意义。")
    check(any(f.line == 2 for f in findings), "行号定位正确")

    # 7. 文内重复：干净原创文本应接近 0
    r = check_plagiarism("量子纠缠态在超导电路中的相干时间测得为 93 微秒，误差棒见图三。")
    check(r.rate == 0.0, "原创短文本重复度为 0：{0}%".format(r.rate))

    # 8. 自我重复：只统计冗余副本（首次出现不计入）
    unit = "本研究采用问卷调查方法收集数据并进行分析。"
    dup = unit * 3
    r = check_plagiarism(dup)
    seg = r.segments[0] if r.segments else None
    check(seg is not None and seg.source == "自我重复",
          "自我重复被检出：片段来源 {0}".format(seg.source if seg else "无"))
    # 3 次 × 20 字 = 60 字，其中 2 份冗余 = 40 字
    check(r.self_chars == 40,
          "自我重复只算冗余副本：{0} 字（期望 40）".format(r.self_chars))
    check(r.self_rate == round(40 / 60 * 100, 1),
          "自我重复率 {0}%（期望 66.7%）".format(r.self_rate))

    # 9. 常见学术表述重合
    r = check_plagiarism("综上所述，本研究得出以下主要结论，希望对后续研究提供一定的参考和借鉴。")
    check(any(s.source == "常见表述" for s in r.segments),
          "常见表述重合被检出：重复度 {0}%".format(r.rate))
    check(r.common_chars > 0 and r.self_chars == 0,
          "常见表述归类正确：常见 {0} 字 / 自我 {1} 字".format(r.common_chars, r.self_chars))
    check(0 <= r.rate <= 100, "重复度在 0-100 之间：{0}".format(r.rate))

    # 10. 两类互斥，合计 = 自我 + 常见
    text = open(os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "examples", "demo_paper.txt"), encoding="utf-8").read()
    findings, stats = analyze(text)
    r = check_plagiarism(text, findings=findings)
    check(r.dup_chars == r.self_chars + r.common_chars,
          "两类互斥：合计 {0} = 自我 {1} + 常见 {2}".format(
              r.dup_chars, r.self_chars, r.common_chars))
    check(abs(r.rate - (r.self_rate + r.common_rate)) < 0.2,
          "重复度 {0}% ≈ 自我 {1}% + 常见 {2}%".format(
              r.rate, r.self_rate, r.common_rate))

    # 11. AI 味交叉标注
    check(any(s.ai_hit for s in r.segments),
          "重复片段与 AI 味规则交叉标注生效")

    # 12. 不涉及他人论文比对：口径说明必须写明
    check("不与" in r.note and "自我重复" in r.note,
          "口径说明写明仅检测自我重复与常见表述")

    print("\n全部测试通过。")


if __name__ == "__main__":
    main()
