# -*- coding: utf-8 -*-
"""简单自测：不依赖 pytest，直接运行 python tests/test_detector.py。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from analyzer import analyze  # noqa: E402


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

    print("\n全部测试通过。")


if __name__ == "__main__":
    main()
