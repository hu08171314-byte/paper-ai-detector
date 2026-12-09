# -*- coding: utf-8 -*-
"""ai_api 单元测试：全部 mock，不联网、不消耗 token。

运行：python tests/test_ai_api.py
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ai_api  # noqa: E402


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)


TEXT = "第一行正常。\n随着人工智能技术的不断发展，其在教育领域应用广泛。\n综上所述，本研究具有重要意义。"


def fake_body(score=78, verdict="高"):
    return {"choices": [{"message": {"content": json.dumps({
        "score": score,
        "verdict": verdict,
        "summary": "结构机械、信息密度低。",
        "issues": [
            {"quote": "综上所述，本研究具有重要意义", "reason": "空洞拔高",
             "suggestion": "写明具体贡献", "severity": "高"},
            {"quote": "这一段原文里并不存在", "reason": "测试未定位",
             "suggestion": "无", "severity": "低"},
        ],
        "rewrite_tips": ["补充具体数据", "删去万能开头"],
    }, ensure_ascii=False)}}]}


def main():
    # 1. 预设完整
    check(all(k in ai_api.PRESETS for k in ("deepseek", "qwen", "kimi", "glm", "openai", "custom")),
          "六类服务商预设齐全")

    # 2. 默认配置不硬编码密钥
    check(ai_api.default_config()["api_key"] == "", "默认配置不含密钥")
    check("sk-" not in open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                         "ai_api.py"), encoding="utf-8").read(),
          "源码中不含任何 sk- 密钥")

    # 3. 预设切换保留 key
    cfg = ai_api.default_config()
    cfg["api_key"] = "sk-test-key"
    ai_api.apply_preset(cfg, "qwen")
    check(cfg["provider"] == "qwen" and "dashscope" in cfg["base_url"] and cfg["api_key"] == "sk-test-key",
          "切换服务商保留已填密钥")

    # 4. endpoint 拼接
    check(ai_api._endpoint("https://api.deepseek.com/v1/") == "https://api.deepseek.com/v1/chat/completions",
          "Base URL 正确拼接 /chat/completions")
    check(ai_api._endpoint("https://x/v1/chat/completions") == "https://x/v1/chat/completions",
          "已含完整路径时不重复拼接")

    # 5. 解析：代码块 JSON + 行号定位
    raw = "```json\n" + json.dumps({
        "score": 78, "verdict": "高", "summary": "空泛。",
        "issues": [{"quote": "综上所述，本研究具有重要意义", "reason": "空洞拔高",
                    "suggestion": "写明具体贡献", "severity": "高"}],
        "rewrite_tips": ["补数据"],
    }, ensure_ascii=False) + "\n```"
    r = ai_api.parse_result(raw, TEXT, model="test-model")
    check(r.ok and r.score == 78 and r.verdict == "高", "解析代码块包裹的 JSON")
    check(len(r.issues) == 1 and r.issues[0].line == 3, "原文片段定位到第 3 行")

    # 6. 找不到的片段行号为 0（模型幻觉兜底）
    raw2 = json.dumps({"score": 50, "issues": [
        {"quote": "不存在的引文", "reason": "x", "suggestion": "y", "severity": "低"}]}, ensure_ascii=False)
    r2 = ai_api.parse_result(raw2, TEXT)
    check(r2.issues[0].line == 0, "模型幻觉引文不误报行号")

    # 7. verdict 缺省按分数推断
    raw3 = json.dumps({"score": 85, "issues": []}, ensure_ascii=False)
    r3 = ai_api.parse_result(raw3, TEXT)
    check(r3.verdict == "高", "未提供 verdict 时按分数推断")

    # 8. detect_with_api 全流程 mock
    orig_post = ai_api._post_json
    ai_api._post_json = lambda cfg, payload, timeout=None, retry=1: (fake_body(), 200)
    try:
        cfg = ai_api.default_config()
        cfg["api_key"] = "sk-test-key"
        res = ai_api.detect_with_api(TEXT, cfg=cfg)
        check(res.ok and res.score == 78 and len(res.issues) == 2, "完整检测流程（mock HTTP）通过")
        check(res.issues[0].line == 3 and res.issues[1].line == 0, "两条问题行号定位正确")
    finally:
        ai_api._post_json = orig_post

    # 9. 失败封装为 ok=False，不抛异常
    orig_post = ai_api._post_json
    ai_api._post_json = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("401 API Key 无效"))
    try:
        cfg = ai_api.default_config()
        cfg["api_key"] = "bad"
        res = ai_api.detect_with_api(TEXT, cfg=cfg)
        check(not res.ok and "401" in res.error, "HTTP 失败封装为 ok=False 不抛异常")
    finally:
        ai_api._post_json = orig_post

    # 10. 空文本短路
    res = ai_api.detect_with_api("   ", cfg=ai_api.default_config())
    check(not res.ok and "空" in res.error, "空文本短路不请求网络")

    # 11. 报告段落渲染
    res = ai_api.parse_result(json.dumps({"score": 70, "summary": "整体空泛",
        "issues": [{"quote": "综上所述，本研究具有重要意义", "reason": "拔高",
                    "suggestion": "具体化", "severity": "高"}],
        "rewrite_tips": ["补数据"]}, ensure_ascii=False), TEXT)
    md = ai_api.markdown_section(res)
    check("联网 AI 深度检测" in md and "补数据" in md and "第" not in md.split("|")[0],
          "Markdown 报告段落含 AI 检测结果")
    lines = ai_api.summary_lines(res)
    check(any("AI 味强度" in x for x in lines), "控制台摘要含 AI 味强度")

    print("\n全部 ai_api 测试通过（未联网）。")


if __name__ == "__main__":
    main()
