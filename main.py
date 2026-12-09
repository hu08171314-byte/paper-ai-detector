# -*- coding: utf-8 -*-
"""论文 AI 味检测器 — 命令行入口。

用法示例：
  python main.py -f paper.txt
  python main.py -f paper.txt -o report.md --html
  echo "随着社会的不断发展..." | python main.py
  python main.py -t "综上所述，本研究具有重要意义。"
  python main.py --demo
  python main.py -f paper.txt --no-text
"""

import argparse
import os
import sys

from analyzer import analyze
from plagiarism import check_plagiarism
from reporter import print_console, markdown_report, html_report
import ai_api

DEMO_TEXT = """随着人工智能技术的不断发展，其在教育领域的应用日益广泛。众所周知，个性化学习具有重要意义。本文旨在探讨智能导学系统对学习效果的影响。

首先，系统能够根据学生的答题情况进行个性化推荐；其次，它可以为学生提供即时反馈；最后，系统还能生成学习报告。研究发现，实验组成绩显著高于对照组，这说明智能导学系统发挥了重要作用。

综上所述，随着技术的进一步成熟，智能导学系统必将在未来发挥更加重要的作用，为教育事业的发展做出重要贡献。"""


def read_input(args):
    """按优先级读取输入文本：--text > 文件 > stdin。"""
    if args.text:
        return args.text, "命令行文本"
    if args.file:
        path = os.path.abspath(args.file)
        if not os.path.isfile(path):
            print("错误：文件不存在：{0}".format(path), file=sys.stderr)
            sys.exit(2)
        for enc in ("utf-8", "utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=enc) as fh:
                    return fh.read(), path
            except UnicodeDecodeError:
                continue
        print("错误：无法解码文件（尝试 utf-8 / gbk 均失败）：{0}".format(path), file=sys.stderr)
        sys.exit(2)
    if not sys.stdin.isatty():
        return sys.stdin.read(), "标准输入"
    return None, ""


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="论文 AI 味检测器：标出套话、翻译腔、冗余表达、防御性写作等问题。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例：python main.py -f paper.txt -o report.md --html",
    )
    src = parser.add_mutually_exclusive_group()
    src.add_argument("-f", "--file", help="待检测的 .txt / .md 文件")
    src.add_argument("-t", "--text", help="直接检测一段文本")
    parser.add_argument("-o", "--output", help="报告输出路径（Markdown）")
    parser.add_argument("--html", action="store_true", help="同时生成 HTML 报告")
    parser.add_argument("--no-text", action="store_true", help="控制台不打印高亮全文")
    parser.add_argument("--no-color", action="store_true", help="关闭终端颜色")
    parser.add_argument("--demo", action="store_true", help="运行内置示例文本")
    parser.add_argument("--ai", action="store_true",
                        help="联网调用大模型做语义级深度检测（需先配置 API，见 README）")
    parser.add_argument("--ai-config", action="store_true",
                        help="查看当前 API 配置（不打印完整密钥）")
    parser.add_argument("--test-api", action="store_true",
                        help="测试 API 连接是否可用")
    args = parser.parse_args(argv)

    cfg = ai_api.load_config()

    if args.ai_config:
        key = cfg.get("api_key", "")
        masked = (key[:4] + "…" + key[-4:]) if len(key) > 8 else ("已设置" if key else "未设置")
        print("API 配置文件：{0}".format(ai_api.config_path()))
        print("  服务商：{0}".format(cfg.get("provider", "-")))
        print("  Base URL：{0}".format(cfg.get("base_url", "-")))
        print("  模型：{0}".format(cfg.get("model", "-")))
        print("  API Key：{0}".format(masked))
        return 0

    if args.test_api:
        ok, msg = ai_api.test_connection(cfg)
        print(("连接成功：" if ok else "连接失败：") + msg)
        return 0 if ok else 1

    if args.demo:
        text, source = DEMO_TEXT, "内置示例"
    else:
        text, source = read_input(args)

    if not text or not text.strip():
        parser.print_help()
        print("\n提示：请通过 -f 指定文件、-t 传入文本，或用管道输入内容。", file=sys.stderr)
        return 1

    findings, stats = analyze(text)
    plag = check_plagiarism(text, findings=findings)
    print_console(
        text, findings, stats,
        show_text=not args.no_text, color=not args.no_color, plag=plag,
    )

    ai_result = None
    if args.ai:
        print("\n" + "=" * 64)
        print("正在联网调用大模型做深度检测…")
        ai_result = ai_api.detect_with_api(text, cfg=cfg)
        for line in ai_api.summary_lines(ai_result):
            print(line)

    if args.output:
        out = os.path.abspath(args.output)
        parent = os.path.dirname(out)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(markdown_report(text, findings, stats, source, plag, ai_result))
        print("\nMarkdown 报告已保存：{0}".format(out))
        if args.html:
            html_path = os.path.splitext(out)[0] + ".html"
            with open(html_path, "w", encoding="utf-8") as fh:
                fh.write(html_report(text, findings, stats, source, plag, ai_result))
            print("HTML 报告已保存：{0}".format(html_path))

    # 退出码：仅当作质量门禁时可用，此处始终返回 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
