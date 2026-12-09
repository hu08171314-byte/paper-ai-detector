# -*- coding: utf-8 -*-
"""联网 AI 深度检测模块（OpenAI 兼容接口）。

与本地 rules.py 的「正则扫套话」不同，这里把全文交给大模型，让它从
语义、结构、论证密度等层面判断 AI 写作痕迹，并返回结构化结果。

设计原则
--------
1. 只走 OpenAI 兼容的 /chat/completions，DeepSeek / 通义 / Kimi / 智谱 / OpenAI 都能用。
2. 密钥不写死在代码里：优先读本地配置 ai_config.json，其次读环境变量，
   配置文件加入 .gitignore，不会被提交。
3. 只用标准库 urllib，不引入第三方依赖，方便 PyInstaller 打包。
4. 超时、重试、错误分类都显式处理；任何失败都不影响本地规则检测照常出结果。

返回结构（detect_with_api 的返回值 AIDeepResult）:
    score        0-100，AI 味强度，越高越像 AI 写的
    verdict      "高" / "中" / "低"
    summary      总体判断
    issues       [AIIssue(quote, reason, suggestion, severity, line)]
    rewrite_tips [整体改写建议]
    model        实际使用的模型名
    ok           是否调用成功
    error        失败原因（ok=False 时）
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field, asdict

# ---------------- 服务商预设 ----------------
# base_url 均填到 /v1（或兼容模式根路径），代码会自行补 /chat/completions
PRESETS = {
    "deepseek": {
        "name": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "key_env": "DEEPSEEK_API_KEY",
        "note": "国内可用、便宜，推荐。需到 platform.deepseek.com 申请 key。",
    },
    "qwen": {
        "name": "通义千问",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "key_env": "DASHSCOPE_API_KEY",
        "note": "阿里云百炼 OpenAI 兼容模式，dashscope.console.aliyun.com 申请。",
    },
    "kimi": {
        "name": "Kimi（月之暗面）",
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
        "key_env": "MOONSHOT_API_KEY",
        "note": "平台 platform.moonshot.cn。长文可选 moonshot-v1-32k。",
    },
    "glm": {
        "name": "智谱 GLM",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
        "key_env": "ZHIPU_API_KEY",
        "note": "智谱开放平台 open.bigmodel.cn，flash 模型免费。",
    },
    "openai": {
        "name": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "key_env": "OPENAI_API_KEY",
        "note": "海外接口，需可访问外网。",
    },
    "custom": {
        "name": "自定义（OpenAI 兼容）",
        "base_url": "",
        "model": "",
        "key_env": "",
        "note": "任何实现 OpenAI /chat/completions 的服务，填完整 base_url 与模型名。",
    },
}

DEFAULT_TIMEOUT = 60          # 单次请求超时（秒）
DEFAULT_MAX_TOKENS = 2000     # 结果上限，够用且省 token
MAX_CHARS = 12000             # 单次送入的文本上限，超出截断（模型上下文有限）
RETRY = 1                     # 网络/5xx 时额外重试次数


# ---------------- 配置读写 ----------------
def app_dir():
    """程序所在目录，兼容 PyInstaller 打包后的 exe。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def config_path():
    return os.path.join(app_dir(), "ai_config.json")


def default_config():
    return {
        "provider": "deepseek",
        "base_url": PRESETS["deepseek"]["base_url"],
        "api_key": "",
        "model": PRESETS["deepseek"]["model"],
        "timeout": DEFAULT_TIMEOUT,
    }


def load_config():
    """读取本地配置；缺失/损坏时返回默认值。密钥优先取环境变量。"""
    cfg = default_config()
    path = config_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                saved = json.load(fh)
            if isinstance(saved, dict):
                cfg.update({k: v for k, v in saved.items() if k in cfg})
        except (OSError, ValueError):
            pass
    # 环境变量兜底：即便配置文件里没写 key 也能用
    preset = PRESETS.get(cfg.get("provider", ""), {})
    env_name = preset.get("key_env")
    if not cfg.get("api_key") and env_name:
        cfg["api_key"] = os.environ.get(env_name, "")
    return cfg


def save_config(cfg):
    """保存配置到本地 ai_config.json（该文件已加入 .gitignore）。"""
    path = config_path()
    clean = {
        "provider": cfg.get("provider", "custom"),
        "base_url": cfg.get("base_url", ""),
        "api_key": cfg.get("api_key", ""),
        "model": cfg.get("model", ""),
        "timeout": cfg.get("timeout", DEFAULT_TIMEOUT),
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(clean, fh, ensure_ascii=False, indent=2)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def apply_preset(cfg, provider):
    """按服务商预设填充 base_url 与 model（保留已填的 key）。"""
    p = PRESETS.get(provider)
    if not p:
        return cfg
    cfg["provider"] = provider
    cfg["base_url"] = p["base_url"]
    cfg["model"] = p["model"]
    env_name = p.get("key_env")
    if env_name and not cfg.get("api_key"):
        cfg["api_key"] = os.environ.get(env_name, "")
    return cfg


# ---------------- 结果数据结构 ----------------
@dataclass
class AIIssue:
    quote: str          # 原文片段
    reason: str         # 为什么像 AI
    suggestion: str     # 怎么改
    severity: str = "中"  # 高 / 中 / 低
    line: int = 0       # 在原文中的行号，定位不到为 0

    def as_dict(self):
        return asdict(self)


@dataclass
class AIDeepResult:
    ok: bool = False
    score: float = 0.0              # AI 味强度 0-100
    verdict: str = "-"              # 高 / 中 / 低
    summary: str = ""
    issues: list = field(default_factory=list)      # [AIIssue]
    rewrite_tips: list = field(default_factory=list)
    model: str = ""
    error: str = ""

    def as_dict(self):
        d = asdict(self)
        d["issues"] = [i.as_dict() if isinstance(i, AIIssue) else i for i in self.issues]
        return d


# ---------------- Prompt ----------------
SYSTEM_PROMPT = """你是一位资深的中文学术写作编辑，专门识别「AI 代写痕迹」。
注意：你的任务不是统计套话词典，而是从语义和写法上判断这段文字是否像大模型生成的。

真正需要重点指出的 AI 写作特征（按重要性）：
1. 信息密度低：大段文字只表达了一个常识，缺少具体数据、案例、机制、反例或作者自己的判断。
2. 结构机械：总分总、首先/其次/最后、每段首句都是概括句且段内不再深入，段落节奏高度一致。
3. 正确的废话：结论永远四平八稳、面面俱到，没有任何有风险的具体立场或可证伪的断言。
4. 过渡过于顺滑：每段之间用"因此/然而/此外"平滑衔接，但没有真实的论证张力。
5. 句式与长度高度均匀：连续多句字数接近、结构雷同，缺乏人写文章的长短错落。
6. 抽象名词堆叠：如"赋能、抓手、维度、视角、路径、机制"被泛化使用却没有实指。
7. 缺少学科细节：没有术语的精确用法、没有对局限与误差来源的诚实讨论、没有具体对象。

不要误判以下情况（这些是人写学术文本的正常特征，不应扣分）：
- 必要的不确定性限定（"可能""在一定条件下""本研究尚不能解释"），这是严谨而非 AI 味；
- 术语、公式、参考文献、方法描述、数据、单位；
- 确实需要分点论述的真实并列/递进结构；
- 一篇论文规范应有的摘要、引言、结论套式结构本身。

评分标准：0-100 表示 AI 味强度，越高越像 AI 写的。
- 0-30：具体、有个人判断、有学科细节，基本是人写的；
- 31-55：局部有 AI 腔，但整体可读、有实质内容；
- 56-75：明显 AI 写法，信息空泛、结构机械；
- 76-100：典型 AI 生成，几乎没有个人化内容。

严格只输出一个 JSON 对象，不要输出任何解释文字、不要 markdown 代码块。格式：
{
  "score": 数字,
  "verdict": "高"或"中"或"低",
  "summary": "两三句话说明整体判断依据",
  "issues": [
    {"quote": "原文中逐字截取的问题片段（必须原文出现，不要改写）",
     "reason": "为什么这段像 AI 写的，要具体",
     "suggestion": "具体怎么改，给出可操作的写法",
     "severity": "高"或"中"或"低"}
  ],
  "rewrite_tips": ["整体改写建议1", "整体改写建议2"]
}
最多列 8 条 issues，按严重程度排序。如果确实是人写的、没有 AI 味，issues 返回空数组，score 给低分。"""


def build_user_prompt(text):
    return (
        "请检测下面这段中文学术文本的 AI 写作痕迹。\n"
        "只依据文本本身判断，不要假设它一定是 AI 写的，也不要假设一定是人写的。\n"
        "issues 里的 quote 必须从原文逐字复制，不要改写，以便定位。\n\n"
        "===== 文本开始 =====\n" + text + "\n===== 文本结束 ====="
    )


# ---------------- JSON 解析容错 ----------------
def _extract_json(raw):
    """从模型输出里尽量抠出 JSON 对象，兼容代码块包裹与前后废话。"""
    if not raw:
        raise ValueError("模型返回为空")
    s = raw.strip()
    # 去掉 ```json ... ``` 包裹
    fence = re.search(r"```(?:json)?\s*(.*?)\s*```", s, re.DOTALL | re.IGNORECASE)
    if fence:
        s = fence.group(1).strip()
    # 截取第一个 { 到最后一个 }
    start, end = s.find("{"), s.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("模型未返回 JSON 对象：" + s[:200])
    return json.loads(s[start:end + 1])


def _to_float(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _locate_line(text, quote):
    """把 quote 在原文中定位到行号；找不到返回 0。"""
    if not quote:
        return 0
    q = quote.strip()
    idx = text.find(q)
    if idx < 0:
        # 去掉空白再找一次
        compact = re.sub(r"\s+", "", text)
        cq = re.sub(r"\s+", "", q)
        pos = compact.find(cq)
        if pos < 0:
            return 0
        idx = 0
        seen = 0
        for i, ch in enumerate(text):
            if not ch.isspace():
                seen += 1
            if seen > pos:
                idx = i
                break
    return text.count("\n", 0, idx) + 1


def parse_result(raw, text, model=""):
    """把模型输出解析为 AIDeepResult。"""
    data = _extract_json(raw)
    if not isinstance(data, dict):
        raise ValueError("JSON 顶层不是对象")

    score = max(0.0, min(100.0, _to_float(data.get("score"), 0.0)))
    verdict = str(data.get("verdict", "")).strip()
    if verdict not in ("高", "中", "低"):
        verdict = "高" if score >= 70 else ("中" if score >= 40 else "低")

    issues = []
    raw_issues = data.get("issues", [])
    if isinstance(raw_issues, list):
        for item in raw_issues[:8]:
            if not isinstance(item, dict):
                continue
            quote = str(item.get("quote", "")).strip()
            reason = str(item.get("reason", "")).strip()
            suggestion = str(item.get("suggestion", "")).strip()
            if not quote and not reason:
                continue
            sev = str(item.get("severity", "中")).strip()
            if sev not in ("高", "中", "低"):
                sev = "中"
            issues.append(AIIssue(
                quote=quote, reason=reason, suggestion=suggestion,
                severity=sev, line=_locate_line(text, quote),
            ))

    tips = data.get("rewrite_tips", [])
    if not isinstance(tips, list):
        tips = [str(tips)] if tips else []
    tips = [str(x).strip() for x in tips if str(x).strip()][:8]

    return AIDeepResult(
        ok=True, score=round(score, 1), verdict=verdict,
        summary=str(data.get("summary", "")).strip(),
        issues=issues, rewrite_tips=tips, model=model,
    )


# ---------------- HTTP 调用 ----------------
def _endpoint(base_url):
    b = base_url.rstrip("/")
    if b.endswith("/chat/completions"):
        return b
    return b + "/chat/completions"


def test_connection(cfg=None, timeout=None):
    """测试配置能否连通：发一个极短请求。返回 (ok, message)。"""
    cfg = cfg or load_config()
    key = (cfg.get("api_key") or "").strip()
    base = (cfg.get("base_url") or "").strip()
    model = (cfg.get("model") or "").strip()
    if not key:
        return False, "未填写 API Key。"
    if not base:
        return False, "未填写 Base URL。"
    if not model:
        return False, "未填写模型名。"

    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "只回复两个字：可用"}],
        "max_tokens": 16,
        "temperature": 0,
    }
    try:
        body, _ = _post_json(cfg, payload, timeout=timeout or min(cfg.get("timeout", DEFAULT_TIMEOUT), 20), retry=0)
        content = _response_text(body)
        return True, "连接成功：{0}".format((content or "")[:40])
    except Exception as e:
        return False, "连接失败：{0}".format(e)


def _post_json(cfg, payload, timeout=None, retry=RETRY):
    """POST JSON 到兼容接口，返回 (parsed_json, http_status)。"""
    base = (cfg.get("base_url") or "").strip()
    key = (cfg.get("api_key") or "").strip()
    if not base:
        raise ValueError("未配置 Base URL，请先在「API 设置」里填写。")
    if not key:
        raise ValueError("未配置 API Key，请先在「API 设置」里填写。")

    url = _endpoint(base)
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Authorization": "Bearer " + key,
        "User-Agent": "paper-ai-detector/2.0",
    }
    timeout = timeout or cfg.get("timeout", DEFAULT_TIMEOUT)
    last_err = None
    for attempt in range(retry + 1):
        try:
            req = urllib.request.Request(url, data=data, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw), 200
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                pass
            err = _explain_http_error(e.code, detail)
            if e.code in (408, 429, 500, 502, 503, 504) and attempt < retry:
                last_err = err
                time.sleep(1.2 * (attempt + 1))
                continue
            raise RuntimeError(err)
        except urllib.error.URLError as e:
            last_err = "网络错误：{0}".format(getattr(e, "reason", e))
            if attempt < retry:
                time.sleep(1.2 * (attempt + 1))
                continue
            raise RuntimeError(last_err)
        except (ValueError, json.JSONDecodeError) as e:
            raise RuntimeError("接口返回的不是合法 JSON：{0}".format(e))
    raise RuntimeError(last_err or "请求失败")


def _explain_http_error(code, detail):
    common = {
        400: "请求格式错误（400），请检查模型名与参数。",
        401: "API Key 无效或已过期（401），请检查密钥。",
        403: "无权限访问该模型或服务（403）。",
        404: "接口地址或模型名不存在（404），请检查 Base URL 与模型名。",
        429: "请求过于频繁或额度不足（429），请稍后再试。",
    }
    msg = common.get(code, "接口返回 HTTP {0}".format(code))
    if detail:
        try:
            obj = json.loads(detail)
            inner = obj.get("error", {})
            if isinstance(inner, dict) and inner.get("message"):
                msg += "：" + str(inner["message"])[:200]
        except Exception:
            msg += "：" + detail[:160]
    return msg


def _response_text(body):
    try:
        choices = body.get("choices") or []
        if not choices:
            return ""
        msg = choices[0].get("message") or {}
        return (msg.get("content") or "").strip()
    except Exception:
        return ""


def detect_with_api(text, cfg=None, progress=None):
    """联网深度检测。返回 AIDeepResult（任何失败都封装为 ok=False，不抛异常）。

    progress: 可选回调 fn(stage_str)，用于 GUI 显示进度。
    """
    cfg = cfg or load_config()
    model = cfg.get("model", "")
    result = AIDeepResult(model=model)
    if not text or not text.strip():
        result.error = "文本为空。"
        return result

    original = text
    truncated = len(text) > MAX_CHARS
    if truncated:
        text = text[:MAX_CHARS]

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt(text)},
        ],
        "max_tokens": DEFAULT_MAX_TOKENS,
        "temperature": 0.2,
    }
    # 部分服务支持 JSON mode，能显著提升结构稳定性；不支持的服务会忽略该字段
    payload["response_format"] = {"type": "json_object"}

    if progress:
        progress("正在连接 {0} …".format(cfg.get("provider", "API")))
    try:
        body, _ = _post_json(cfg, payload)
    except Exception as e:
        # 若因 response_format 不被支持而 400，去掉该字段重试一次
        if "400" in str(e) and "response_format" in json.dumps(payload, ensure_ascii=False):
            payload2 = dict(payload)
            payload2.pop("response_format", None)
            try:
                body, _ = _post_json(cfg, payload2)
            except Exception as e2:
                result.error = str(e2)
                return result
        else:
            result.error = str(e)
            return result

    if progress:
        progress("正在解析模型判断…")
    raw = _response_text(body)
    try:
        parsed = parse_result(raw, original, model=model)
    except Exception as e:
        result.error = "解析模型结果失败：{0}".format(e)
        result.summary = (raw or "")[:400]
        return result
    if truncated:
        parsed.summary += "（文本超过 {0} 字，仅分析前 {0} 字）".format(MAX_CHARS)
    return parsed


# ---------------- 报告片段（供 GUI / 命令行 / 报告复用） ----------------
def summary_lines(result):
    if not result.ok:
        return ["联网 AI 深度检测：失败 — {0}".format(result.error)]
    lines = [
        "联网 AI 深度检测：AI 味强度 {0}/100 — {1}".format(result.score, result.verdict),
        "  模型：{0}".format(result.model or "-"),
    ]
    if result.summary:
        lines.append("  判断：" + result.summary)
    for i, iss in enumerate(result.issues, 1):
        loc = "第{0}行".format(iss.line) if iss.line else "位置未定位"
        lines.append("  {0}. [{1}][{2}] {3}".format(i, loc, iss.severity, iss.quote[:40]))
        lines.append("     原因：" + iss.reason)
        lines.append("     建议：" + iss.suggestion)
    if result.rewrite_tips:
        lines.append("  整体改写建议：")
        for t in result.rewrite_tips:
            lines.append("    - " + t)
    return lines


def markdown_section(result):
    """生成可拼进 Markdown 报告的段落。"""
    if result is None:
        return ""
    out = ["", "## 联网 AI 深度检测（大模型语义判断）", ""]
    if not result.ok:
        out += ["> 检测失败：{0}".format(result.error)]
        return "\n".join(out)
    out += [
        "- AI 味强度：**{0}/100 — {1}**".format(result.score, result.verdict),
        "- 模型：{0}".format(result.model or "-"),
        "",
        result.summary,
        "",
        "| # | 行 | 等级 | 原文片段 | 原因 | 修改建议 |",
        "| ---: | ---: | :---: | --- | --- | --- |",
    ]
    if not result.issues:
        out.append("| - | - | - | - | 未发现明显 AI 写作痕迹 | - |")
    for i, iss in enumerate(result.issues, 1):
        def esc(x):
            return str(x).replace("\n", " ").replace("|", "\\|")
        loc = str(iss.line) if iss.line else "-"
        out.append("| {0} | {1} | {2} | {3} | {4} | {5} |".format(
            i, loc, iss.severity, esc(iss.quote), esc(iss.reason), esc(iss.suggestion)))
    if result.rewrite_tips:
        out += ["", "**整体改写建议**", ""]
        out += ["{0}. {1}".format(i, t) for i, t in enumerate(result.rewrite_tips, 1)]
    return "\n".join(out)
