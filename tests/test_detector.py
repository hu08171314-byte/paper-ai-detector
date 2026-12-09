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

    # 7. 查重率：干净原创文本应接近 0
    r = check_plagiarism("量子纠缠态在超导电路中的相干时间测得为 93 微秒，误差棒见图三。")
    check(r.rate == 0.0, "原创短文本查重率为 0：{0}%".format(r.rate))

    # 8. 查重率：自我重复应被检出
    dup = "本研究采用问卷调查方法收集数据并进行分析。" * 3
    r = check_plagiarism(dup)
    check(r.rate > 0 and any(s.source in ("自我重复", "混合重复") for s in r.segments),
          "自我重复被检出：查重率 {0}%，片段 {1}".format(r.rate, len(r.segments)))

    # 9. 查重率：公共语料重合应被检出
    r = check_plagiarism("综上所述，本研究得出以下主要结论，希望对后续研究提供一定的参考和借鉴。")
    check(any(s.source in ("公共语料", "混合重复") for s in r.segments),
          "公共语料重合被检出：查重率 {0}%".format(r.rate))
    check(0 <= r.rate <= 100, "查重率在 0-100 之间：{0}".format(r.rate))

    # 10. 重叠命中只扣一次分（B01 与 T02 覆盖同一句）
    text = "为社会发展做出了巨大贡献。"
    findings, stats = analyze(text)
    covered = sum(f.end - f.start for f in findings)
    check(covered <= len(text), "重叠区间不重复计分：{0} 处，覆盖 {1}/{2} 字".format(
        len(findings), covered, len(text)))

    # 11. 参考文献与转引原文不计为问题
    quoted = (
        '如表1所示，作者原文写道：“随着经济的不断发展，该地区具有重要的意义”。\n'
        "参考文献\n"
        "[1] 张三. 随着城市化不断发展的重要意义[J]. 城市研究, 2020."
    )
    findings, stats = analyze(quoted)
    check(stats["total"] == 0, "引用/参考文献被屏蔽：命中 {0} 处".format(stats["total"]))

    # 12. 少量“可能”属于正常的学术限定，不扣分
    hedge = (
        "本研究采用面板固定效应模型，控制地区与年份双重固定效应，样本覆盖2015—2023年31个省份。"
        "基准回归结果显示，数字化水平对制造业效率的系数为0.184，在1%水平上显著。"
        "考虑到政策实施存在时滞，这一效应可能被低估。"
        "此外，中西部地区受基础设施约束，其边际效应可能弱于东部。"
        "需要说明的是，本文未剔除企业层面的异质性冲击，结论可能受此影响。"
    )
    findings, stats = analyze(hedge)
    check(all(f.rule_id != "D01" for f in findings),
          "少量“可能”不计分：命中 {0} 处".format(stats["total"]))

    # 13. “可能”堆叠到高密度时才被标记
    dense = "可能" * 40
    findings, stats = analyze(dense)
    check(any(f.rule_id == "D01" for f in findings),
          "高密度“可能”被标记：命中 {0} 处".format(stats["total"]))

    # 14. 人类正常段落与 AI 套话段落必须拉开差距
    human = (
        "本研究选取深圳市2019—2023年的逐日气象与用电数据，采用多元线性回归分析气温对日均用电量的影响。\n"
        "回归结果显示，气温每上升1℃，日均用电量增加约3.2%（p<0.01）。该效应在夏季更明显，可能源于空调负荷的集中释放。\n"
        "由于数据限制，样本仅覆盖一个城市，结论在外推时需要谨慎。图1给出了残差的分布情况。"
    )
    ai_like = (
        "随着信息技术的不断发展，人工智能在教育领域的应用日益广泛，具有重要的理论意义和实践价值。\n"
        "本文旨在探讨人工智能技术对教学模式的影响。首先，人工智能能够提升教学效率；其次，它可以优化资源配置；最后，它促进了教育公平。\n"
        "综上所述，人工智能在教育中的应用发挥了重要作用，为社会发展做出了巨大贡献。\n"
        "值得注意的是，相关研究仍然存在一定程度的不足，因此需要进一步深入研究。"
    )
    _, h_stats = analyze(human)
    _, a_stats = analyze(ai_like)
    check(h_stats["score"] >= 80, "人类正常段落判为自然：{0} 分（{1}）".format(
        h_stats["score"], h_stats["grade"]))
    check(a_stats["score"] <= 40, "AI 套话段落判为明显：{0} 分（{1}）".format(
        a_stats["score"], a_stats["grade"]))
    check(h_stats["score"] - a_stats["score"] >= 40,
          "两段差距充分：{0} vs {1}".format(h_stats["score"], a_stats["score"]))

    # 15. 长度归一化：同一段落重复 10 份与 20 份，密度一致、分数一致
    ten = ai_like * 10
    twenty = ai_like * 20
    _, t_stats = analyze(ten)
    _, w_stats = analyze(twenty)
    check(abs(t_stats["per_100_chars"] - w_stats["per_100_chars"]) < 0.2,
          "长度不影响密度判定：10 份 {0} vs 20 份 {1}".format(
              t_stats["per_100_chars"], w_stats["per_100_chars"]))
    check(abs(t_stats["score"] - w_stats["score"]) < 5,
          "长度不影响评分：{0} vs {1}".format(t_stats["score"], w_stats["score"]))

    print("\n全部测试通过。")


if __name__ == "__main__":
    main()
